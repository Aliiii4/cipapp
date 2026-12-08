"""CIP office area. Faculty and other AUI staff get a read-only view of student progress."""
from datetime import date

import psycopg
from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, url_for

from . import db, queries
from .auth import hash_password, login_required

bp = Blueprint("cip", __name__, url_prefix="/cip")


def _me():
    return g.user["user_id"]


def _min():
    return current_app.config["MIN_HOURS"]


@bp.route("/")
@login_required("cip", "faculty")
def dashboard():
    counts = db.one("""
        SELECT (SELECT COUNT(*) FROM institution WHERE verification_status IS DISTINCT FROM 'Verified') AS ngos,
               (SELECT COUNT(*) FROM opportunity o WHERE NOT EXISTS (
                    SELECT 1 FROM certification c WHERE c.institution_id = o.institution_id
                      AND c.opp_num = o.opp_num AND c.valid_until >= CURRENT_DATE)) AS to_certify,
               (SELECT COUNT(*) FROM timesheet WHERE status = 'Signed') AS timesheets,
               (SELECT COUNT(*) FROM evaluation WHERE validation_status = 'Pending') AS evaluations,
               (SELECT COUNT(*) FROM course_access_grant WHERE grant_status = 'Pending') AS grants""")
    q = request.args.get("q", "").strip()
    where, params = "", None
    if q:
        where = """WHERE u.fname ILIKE %(l)s OR u.lname ILIKE %(l)s OR s.university_id ILIKE %(l)s
                   OR s.major ILIKE %(l)s"""
        params = {"l": f"%{q}%"}
    students = queries.student_progress(where, params, _min())
    eligible = sum(1 for s in students if s["eligible"] and not s["grant_status"])
    return render_template("cip/dashboard.html", counts=counts, students=students, q=q, eligible=eligible)


@bp.route("/students/<int:student_id>")
@login_required("cip", "faculty", "registrar")
def student(student_id):
    """Everything about one student - useful to prepare the round table."""
    s = queries.student_progress("WHERE s.user_id = %s", (student_id,), _min())
    if not s:
        abort(404)
    from .student import APPLICATIONS_SQL, issues_with_replies
    apps = db.all(APPLICATIONS_SQL, (student_id,))
    evals = db.all("""SELECT e.*, i.name AS institution, w.fname AS writer_fname, w.lname AS writer_lname
                      FROM evaluation e JOIN application a ON a.application_id = e.application_id
                      JOIN institution i ON i.institution_id = a.institution_id
                      JOIN "user" w ON w.user_id = e.written_by
                      WHERE a.applicant_id = %s""", (student_id,))
    skills = db.all("""SELECT sk.skill_name, ss.level FROM student_skill ss JOIN skills sk USING (skill_id)
                       WHERE ss.user_id = %s ORDER BY sk.skill_name""", (student_id,))
    tasks = db.all("""SELECT ta.*, t.task_title, i.name AS institution FROM task_assignment ta
                      JOIN task t ON t.task_id = ta.task_id JOIN institution i ON i.institution_id = t.institution_id
                      WHERE ta.assignee_id = %s ORDER BY ta.scheduled_date""", (student_id,))
    grants = db.all("""SELECT g.*, r.fname AS req_fname, r.lname AS req_lname,
                              p.fname AS proc_fname, p.lname AS proc_lname
                       FROM course_access_grant g JOIN "user" r ON r.user_id = g.requested_by
                       LEFT JOIN "user" p ON p.user_id = g.processed_by
                       WHERE g.grantee_id = %s ORDER BY g.requested_at DESC""", (student_id,))
    return render_template("cip/student.html", s=s[0], apps=apps, evals=evals, skills=skills,
                           tasks=tasks, grants=grants,
                           issues=issues_with_replies("r.reported_by = %s", (student_id,)))


# ---------------- institutions (NGOs) ----------------
@bp.route("/institutions", methods=["GET", "POST"])
@login_required("cip")
def institutions():
    f = request.form
    if request.method == "POST" and f.get("form") == "verify":
        status = "Verified" if f.get("decision") == "verify" else "Rejected"
        iid = f.get("institution_id", type=int)
        old = db.value("SELECT verification_status FROM institution WHERE institution_id = %s", (iid,))
        db.run("""UPDATE institution SET verification_status = %s, verified_by = %s,
                  verification_date = CURRENT_DATE WHERE institution_id = %s""", (status, _me(), iid))
        db.notify_many(db.staff_of_institution(iid), f"The CIP office set your institution to '{status}'.")
        db.audit(_me(), "UPDATE", "institution", f"verification_status={old}", f"verification_status={status}")
        db.commit()
        flash(f"Institution {status.lower()}.", "good")
        return redirect(url_for("cip.institutions"))

    if request.method == "POST" and f.get("form") == "institution":
        needed = ["name", "description", "address", "contact_name", "contact_title",
                  "contact_phone", "contact_email"]
        if any(not f.get(k, "").strip() for k in needed) or not f.get("category_id"):
            flash("Please fill in every field of the new institution.", "bad")
        else:
            email = f["contact_email"].strip().lower()
            contact = db.value("SELECT contact_id FROM contact_person WHERE LOWER(contact_email) = %s", (email,))
            if not contact:
                contact = db.next_id("contact_person")
                db.run("""INSERT INTO contact_person (contact_id, contact_name, contact_title, contact_phone,
                              contact_email) VALUES (%s, %s, %s, %s, %s)""",
                       (contact, f["contact_name"].strip(), f["contact_title"].strip(),
                        f["contact_phone"].strip(), email))
            iid = db.next_id("institution")
            db.run("""INSERT INTO institution (institution_id, description, name, category_id, contact_id,
                          address, accepts_volunteers, verification_status)
                      VALUES (%s, %s, %s, %s, %s, %s, %s, 'Pending')""",
                   (iid, f["description"].strip(), f["name"].strip(), int(f["category_id"]), contact,
                    f["address"].strip(), "accepts_volunteers" in f))
            db.audit(_me(), "CREATE", "institution", None, f"institution_id={iid}")
            db.commit()
            flash("Institution added with status Pending. Verify it once the visit/check is done.", "good")
        return redirect(url_for("cip.institutions"))

    if request.method == "POST" and f.get("form") == "staff":
        needed = ["fname", "lname", "email", "password", "date_of_birth", "job_title", "start_date"]
        if any(not f.get(k, "").strip() for k in needed) or not f.get("institution_id"):
            flash("Please fill in every field of the NGO staff account.", "bad")
        elif len(f["password"]) < 8:
            flash("The password needs at least 8 characters.", "bad")
        else:
            try:
                uid = db.next_id('"user"')
                db.run("""INSERT INTO "user" (user_id, fname, lname, email, hashed_password, date_of_birth)
                          VALUES (%s, %s, %s, %s, %s, %s)""",
                       (uid, f["fname"].strip(), f["lname"].strip(), f["email"].strip().lower(),
                        hash_password(f["password"]), f["date_of_birth"]))
                n = db.value("""SELECT COALESCE(MAX(SUBSTRING(staff_code FROM 4)::int), 0) + 1
                                FROM institution_staff WHERE staff_code ~ '^IS-[0-9]+$'""")
                db.run("""INSERT INTO institution_staff (user_id, job_title, start_date, is_supervisor,
                              staff_code, institution_id) VALUES (%s, %s, %s, %s, %s, %s)""",
                       (uid, f["job_title"].strip(), f["start_date"], "is_supervisor" in f,
                        f"IS-{n:04d}", int(f["institution_id"])))
                db.audit(_me(), "CREATE", "user", None, f"role=institution_staff; email={f['email'].strip().lower()}")
                db.commit()
                flash("NGO staff account created. Share the email and password with them.", "good")
            except psycopg.errors.UniqueViolation:
                db.rollback()
                flash("A user with this email already exists.", "bad")
        return redirect(url_for("cip.institutions"))

    rows = db.all("""
        SELECT i.*, c.category_name, cp.contact_name, cp.contact_email, cp.contact_phone,
               v.fname AS verifier_fname, v.lname AS verifier_lname,
               (SELECT COUNT(*) FROM institution_staff s WHERE s.institution_id = i.institution_id) AS staff,
               (SELECT COUNT(*) FROM opportunity o WHERE o.institution_id = i.institution_id) AS opps
        FROM institution i JOIN category c ON c.category_id = i.category_id
        JOIN contact_person cp ON cp.contact_id = i.contact_id
        LEFT JOIN "user" v ON v.user_id = i.verified_by
        ORDER BY (i.verification_status = 'Verified'), i.name""")
    return render_template("cip/institutions.html", rows=rows, categories=queries.categories())


# ---------------- certifications of opportunities ----------------
@bp.route("/certifications", methods=["GET", "POST"])
@login_required("cip")
def certifications():
    if request.method == "POST":
        iid = request.form.get("institution_id", type=int)
        num = request.form.get("opp_num", type=int)
        approve = request.form.get("decision") == "approve"
        valid_until = request.form.get("valid_until") if approve else date.today().isoformat()
        opp = db.one("SELECT title FROM opportunity WHERE institution_id = %s AND opp_num = %s", (iid, num))
        if not opp or not valid_until:
            flash("Choose an opportunity and a validity date.", "bad")
            return redirect(url_for("cip.certifications"))
        status = "Approved" if approve else "Rejected"
        cid = db.next_id("certification")
        db.run("""INSERT INTO certification (certif_id, certif_status, decision_date, valid_until, approved_by,
                      opp_num, institution_id) VALUES (%s, %s, CURRENT_DATE, %s, %s, %s, %s)""",
               (cid, status, valid_until, _me(), num, iid))
        db.notify_many(db.staff_of_institution(iid),
                       f"The CIP office {status.lower()} the certification of '{opp['title']}'.")
        db.audit(_me(), "APPROVE" if approve else "REJECT", "certification",
                 "certif_status=Pending", f"certif_status={status}")
        db.commit()
        flash(f"Certification {status.lower()} for '{opp['title']}'.", "good")
        return redirect(url_for("cip.certifications"))
    opps = queries.opportunities(order="is_certified, i.name, o.opp_num")
    default_until = date(date.today().year + (1 if date.today().month >= 7 else 0),
                         1 if date.today().month >= 7 else 6, 31 if date.today().month >= 7 else 30)
    return render_template("cip/certifications.html", opps=opps, default_until=default_until)


# ---------------- timesheets ----------------
@bp.route("/timesheets")
@login_required("cip", "faculty")
def timesheets():
    rows = db.all("""
        SELECT ts.*, u.fname, u.lname, o.title, i.name AS institution,
               (SELECT COUNT(*) FROM timesheet_entry e WHERE e.timesheet_id = ts.timesheet_id) AS days
        FROM timesheet ts JOIN application a ON a.application_id = ts.application_id
        JOIN "user" u ON u.user_id = a.applicant_id
        JOIN institution i ON i.institution_id = a.institution_id
        JOIN opportunity o ON o.institution_id = a.institution_id AND o.opp_num = a.opp_num
        ORDER BY CASE ts.status WHEN 'Signed' THEN 0 WHEN 'Submitted' THEN 1 WHEN 'Draft' THEN 2 ELSE 3 END,
                 u.lname""")
    return render_template("timesheet_list.html", rows=rows, title="All timesheets", show_institution=True,
                           lede="Timesheets signed by the NGO wait for your approval. Open one to approve it.")


# ---------------- evaluations ----------------
@bp.route("/evaluations", methods=["GET", "POST"])
@login_required("cip", "faculty")
def evaluations():
    if request.method == "POST":
        if g.user["role"] != "cip":
            abort(403)
        eid = request.form.get("eval_id", type=int)
        status = "Validated" if request.form.get("decision") == "validate" else "Rejected"
        e = db.one("""SELECT e.eval_id, a.applicant_id, a.institution_id FROM evaluation e
                      JOIN application a ON a.application_id = e.application_id
                      WHERE e.eval_id = %s AND e.validation_status = 'Pending'""", (eid,))
        if not e:
            abort(404)
        db.run("""UPDATE evaluation SET validation_status = %s, validated_by = %s,
                  validation_date = CURRENT_DATE WHERE eval_id = %s""", (status, _me(), eid))
        db.notify(e["applicant_id"], f"Your CIP evaluation has been {status.lower()} by the CIP office.")
        if status == "Rejected":
            db.notify_many(db.staff_of_institution(e["institution_id"]),
                           "The CIP office did not validate one of your evaluations. Please contact them.")
        db.audit(_me(), "VALIDATE", "evaluation", "validation_status=Pending", f"validation_status={status}")
        db.commit()
        flash(f"Evaluation {status.lower()}.", "good")
        return redirect(url_for("cip.evaluations"))
    rows = db.all("""
        SELECT e.*, a.applicant_id, u.fname, u.lname, i.name AS institution, o.title, ts.total_hours,
               w.fname AS writer_fname, w.lname AS writer_lname, v.fname AS validator_fname,
               v.lname AS validator_lname
        FROM evaluation e JOIN application a ON a.application_id = e.application_id
        JOIN "user" u ON u.user_id = a.applicant_id
        JOIN institution i ON i.institution_id = a.institution_id
        JOIN opportunity o ON o.institution_id = a.institution_id AND o.opp_num = a.opp_num
        JOIN "user" w ON w.user_id = e.written_by
        LEFT JOIN timesheet ts ON ts.application_id = a.application_id
        LEFT JOIN "user" v ON v.user_id = e.validated_by
        ORDER BY (e.validation_status = 'Pending') DESC, e.eval_id DESC""")
    return render_template("cip/evaluations.html", rows=rows)


# ---------------- course access (inform the Registrar) ----------------
@bp.route("/course-access", methods=["GET", "POST"])
@login_required("cip")
def course_access():
    if request.method == "POST":
        sid = request.form.get("student_id", type=int)
        s = queries.student_progress("WHERE s.user_id = %s", (sid,), _min())
        if not s or not s[0]["eligible"] or s[0]["grant_status"] in ("Pending", "Granted"):
            flash("This student is not eligible, or the Registrar was already informed.", "bad")
            return redirect(url_for("cip.course_access"))
        gid = db.next_id("course_access_grant")
        db.run("""INSERT INTO course_access_grant (grant_id, grant_status, requested_at, grantee_id, requested_by)
                  VALUES (%s, 'Pending', NOW(), %s, %s)""", (gid, sid, _me()))
        db.notify_many(db.aui_staff_of_department(2),
                       f"CIP office request: give {s[0]['fname']} {s[0]['lname']} ({s[0]['university_id']}) "
                       "access to add the CIP course.")
        db.notify(sid, "The CIP office informed the Registrar that you completed your fieldwork hours.")
        db.audit(_me(), "CREATE", "course_access_grant", None, f"grant_id={gid}; grantee_id={sid}")
        db.commit()
        flash("The Registrar has been informed.", "good")
        return redirect(url_for("cip.course_access"))
    students = queries.student_progress(min_hours=_min())
    eligible = [s for s in students if s["eligible"] and s["grant_status"] not in ("Pending", "Granted")]
    almost = [s for s in students if not s["eligible"] and s["placements_count"] and not s["grant_status"]]
    grants = db.all("""
        SELECT g.*, u.fname, u.lname, st.university_id, r.fname AS req_fname, r.lname AS req_lname,
               p.fname AS proc_fname, p.lname AS proc_lname
        FROM course_access_grant g JOIN "user" u ON u.user_id = g.grantee_id
        JOIN student st ON st.user_id = g.grantee_id
        JOIN "user" r ON r.user_id = g.requested_by LEFT JOIN "user" p ON p.user_id = g.processed_by
        ORDER BY g.requested_at DESC""")
    return render_template("cip/course_access.html", eligible=eligible, almost=almost, grants=grants)


@bp.route("/audit")
@login_required("cip")
def audit():
    rows = db.all("""SELECT l.*, u.fname, u.lname FROM audit_log l JOIN "user" u ON u.user_id = l.user_id
                     ORDER BY l.logged_at DESC LIMIT 200""")
    return render_template("cip/audit.html", rows=rows)
