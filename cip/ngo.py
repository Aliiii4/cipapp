"""NGO (partner institution) staff area."""
import psycopg
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from . import db, queries
from .student import issues_with_replies
from .auth import login_required

bp = Blueprint("ngo", __name__, url_prefix="/ngo")

SATISFACTION = ["Excellent", "Very Good", "Good", "Fair", "Poor"]
MODES = ["On-site", "Hybrid", "Online"]
TASK_TYPES = ["Face to face", "Online"]
ASSIGNMENT_STATUS = ["Scheduled", "In Progress", "Completed", "Cancelled"]


def _iid():
    return g.user["institution_id"]


def _me():
    return g.user["user_id"]


@bp.route("/")
@login_required("ngo")
def dashboard():
    ngo = db.one("""SELECT i.*, c.category_name, cp.contact_name, cp.contact_email, cp.contact_phone
                    FROM institution i JOIN category c ON c.category_id = i.category_id
                    JOIN contact_person cp ON cp.contact_id = i.contact_id
                    WHERE i.institution_id = %s""", (_iid(),))
    counts = db.one("""
        SELECT
          (SELECT COUNT(*) FROM application WHERE institution_id = %(i)s AND status = 'Pending') AS pending,
          (SELECT COUNT(*) FROM application WHERE institution_id = %(i)s AND status = 'Accepted') AS active,
          (SELECT COUNT(*) FROM timesheet ts JOIN application a ON a.application_id = ts.application_id
            WHERE a.institution_id = %(i)s AND ts.status = 'Submitted') AS to_sign,
          (SELECT COUNT(*) FROM timesheet ts JOIN application a ON a.application_id = ts.application_id
            LEFT JOIN evaluation e ON e.application_id = a.application_id
            WHERE a.institution_id = %(i)s AND ts.status IN ('Signed', 'Approved') AND e.eval_id IS NULL) AS to_evaluate,
          (SELECT COUNT(*) FROM issue_report r JOIN task t ON t.task_id = r.task_id
            WHERE t.institution_id = %(i)s AND r.issue_status <> 'Resolved') AS open_issues
        """, {"i": _iid()})
    students = db.all("""
        SELECT a.application_id, u.fname, u.lname, o.title, a.status, ts.timesheet_id,
               ts.status AS timesheet_status, ts.total_hours
        FROM application a JOIN "user" u ON u.user_id = a.applicant_id
        JOIN opportunity o ON o.institution_id = a.institution_id AND o.opp_num = a.opp_num
        LEFT JOIN timesheet ts ON ts.application_id = a.application_id
        WHERE a.institution_id = %s AND a.status IN ('Accepted', 'Completed')
        ORDER BY (a.status = 'Completed'), u.lname""", (_iid(),))
    return render_template("ngo/dashboard.html", ngo=ngo, counts=counts, students=students)


# ---------------- applications ----------------
@bp.route("/applications")
@login_required("ngo")
def applications():
    rows = db.all("""
        SELECT a.*, u.fname, u.lname, u.email, st.major, st.year_status, st.university_id,
               o.title, o.capacity, d.fname AS decider_fname, d.lname AS decider_lname,
               (SELECT STRING_AGG(sk.skill_name || COALESCE(' (' || ss.level || ')', ''), ', ' ORDER BY sk.skill_name)
                  FROM student_skill ss JOIN skills sk ON sk.skill_id = ss.skill_id
                 WHERE ss.user_id = a.applicant_id) AS student_skills,
               (SELECT COUNT(*) FROM application x WHERE x.institution_id = a.institution_id
                  AND x.opp_num = a.opp_num AND x.status IN ('Accepted', 'Completed')) AS seats_taken
        FROM application a
        JOIN "user" u ON u.user_id = a.applicant_id
        JOIN student st ON st.user_id = a.applicant_id
        JOIN opportunity o ON o.institution_id = a.institution_id AND o.opp_num = a.opp_num
        LEFT JOIN "user" d ON d.user_id = a.decided_by
        WHERE a.institution_id = %s
        ORDER BY (a.status <> 'Pending'), a.decided_at DESC NULLS FIRST, a.application_id DESC""",
                  (_iid(),))
    return render_template("ngo/applications.html",
                           pending=[r for r in rows if r["status"] == "Pending"],
                           decided=[r for r in rows if r["status"] != "Pending"])


@bp.route("/applications/<int:app_id>/decide", methods=["POST"])
@login_required("ngo")
def decide(app_id):
    a = db.one("""SELECT a.*, o.title, o.capacity,
                    (SELECT COUNT(*) FROM application x WHERE x.institution_id = a.institution_id
                       AND x.opp_num = a.opp_num AND x.status IN ('Accepted', 'Completed')) AS taken
                  FROM application a
                  JOIN opportunity o ON o.institution_id = a.institution_id AND o.opp_num = a.opp_num
                  WHERE a.application_id = %s AND a.institution_id = %s AND a.status = 'Pending'""",
               (app_id, _iid()))
    if not a:
        abort(404)
    decision = "Accepted" if request.form.get("decision") == "accept" else "Rejected"
    if decision == "Accepted" and a["taken"] >= a["capacity"]:
        flash("This opportunity is already full. Raise its capacity or reject the application.", "bad")
        return redirect(url_for("ngo.applications"))
    db.run("""UPDATE application SET status = %s, decision = %s, decided_by = %s, decided_at = NOW()
              WHERE application_id = %s""", (decision, decision, _me(), app_id))
    if decision == "Accepted":
        supervisor = _me() if g.user["is_supervisor"] else db.value(
            """SELECT user_id FROM institution_staff WHERE institution_id = %s AND is_supervisor
               ORDER BY user_id LIMIT 1""", (_iid(),)) or _me()
        db.run("""INSERT INTO supervising (supervisor_id, supervisee_id, start_date)
                  VALUES (%s, %s, CURRENT_DATE) ON CONFLICT DO NOTHING""",
               (supervisor, a["applicant_id"]))
        db.ensure_timesheet(app_id)
        db.notify(a["applicant_id"], f"Your application to {a['title']} has been accepted. "
                                     "Contact the NGO to agree on your tasks; your timesheet is ready.")
    else:
        db.notify(a["applicant_id"], f"Your application to {a['title']} was not accepted.")
    db.audit(_me(), "DECIDE", "application", "status=Pending", f"status={decision}")
    db.commit()
    flash(f"Application {decision.lower()}.", "good" if decision == "Accepted" else "info")
    return redirect(url_for("ngo.applications"))


# ---------------- opportunities ----------------
@bp.route("/opportunities", methods=["GET", "POST"])
@login_required("ngo")
def opportunities():
    if request.method == "POST":
        f = request.form
        try:
            capacity = int(f.get("capacity", 0))
        except ValueError:
            capacity = 0
        required = [k for k in ("title", "description", "location", "semester") if not f.get(k, "").strip()]
        if required or capacity < 1 or f.get("mode") not in MODES:
            flash("Please fill in every field (capacity of at least 1).", "bad")
        else:
            db.run("LOCK TABLE opportunity IN EXCLUSIVE MODE")
            num = db.value("SELECT COALESCE(MAX(opp_num), 0) + 1 FROM opportunity WHERE institution_id = %s",
                           (_iid(),))
            db.run("""INSERT INTO opportunity (institution_id, opp_num, title, description, location,
                          mode, capacity, semester) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                   (_iid(), num, f["title"].strip(), f["description"].strip(), f["location"].strip(),
                    f["mode"], capacity, f["semester"].strip()))
            for sid in f.getlist("skills"):
                db.run("""INSERT INTO opportunity_skill (institution_id, opp_num, skill_id, is_mandatory)
                          VALUES (%s, %s, %s, %s)""",
                       (_iid(), num, int(sid), f"mandatory_{sid}" in f))
            db.notify_many(db.aui_staff_of_department(1),
                           f"{g.user['institution_name']} published '{f['title'].strip()}' - "
                           "waiting for CIP certification.")
            db.audit(_me(), "CREATE", "opportunity", None, f"institution_id={_iid()}; opp_num={num}")
            db.commit()
            flash("Opportunity created. The CIP office must certify it before students can apply.", "good")
            return redirect(url_for("ngo.opportunities"))
    opps = queries.opportunities("o.institution_id = %s", (_iid(),), order="o.opp_num DESC")
    return render_template("ngo/opportunities.html", opps=opps, skills=queries.all_skills(),
                           modes=MODES)


@bp.route("/opportunities/<int:opp_num>/capacity", methods=["POST"])
@login_required("ngo")
def capacity(opp_num):
    new = request.form.get("capacity", type=int)
    old = db.value("SELECT capacity FROM opportunity WHERE institution_id = %s AND opp_num = %s",
                   (_iid(), opp_num))
    if old is None or not new or new < 1:
        flash("Capacity must be at least 1.", "bad")
    else:
        db.run("UPDATE opportunity SET capacity = %s WHERE institution_id = %s AND opp_num = %s",
               (new, _iid(), opp_num))
        db.audit(_me(), "UPDATE", "opportunity", f"capacity={old}", f"capacity={new}")
        db.commit()
        flash("Capacity updated.", "good")
    return redirect(url_for("ngo.opportunities"))


# ---------------- tasks ----------------
@bp.route("/tasks", methods=["GET", "POST"])
@login_required("ngo")
def tasks():
    f = request.form
    if request.method == "POST" and f.get("form") == "task":
        try:
            hours = float(f.get("task_estimated_hours", 0))
        except ValueError:
            hours = 0
        opp = f.get("opportunity", "")
        if not f.get("task_title", "").strip() or not f.get("task_description", "").strip() \
                or f.get("task_type") not in TASK_TYPES or not (0 < hours < 100) or not opp.isdigit():
            flash("Please fill in the title, description, type, opportunity and hours (0-99).", "bad")
        else:
            tid = db.next_id("task")
            db.run("""INSERT INTO task (task_id, task_title, task_description, task_type, task_estimated_hours,
                          task_location, task_deadline, opp_num, institution_id, created_by)
                      VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                   (tid, f["task_title"].strip(), f["task_description"].strip(), f["task_type"], hours,
                    f.get("task_location", "").strip() or None, f.get("task_deadline") or None,
                    int(opp), _iid(), _me()))
            db.audit(_me(), "CREATE", "task", None, f"task_id={tid}")
            db.commit()
            flash("Task created. You can now assign it to a student.", "good")
            return redirect(url_for("ngo.tasks"))

    if request.method == "POST" and f.get("form") == "assign":
        task = db.one("SELECT task_id, task_title FROM task WHERE task_id = %s AND institution_id = %s",
                      (f.get("task_id", type=int), _iid()))
        student = db.one("""SELECT a.applicant_id FROM application a WHERE a.institution_id = %s
                            AND a.applicant_id = %s AND a.status IN ('Accepted', 'Completed')""",
                         (_iid(), f.get("assignee_id", type=int)))
        if not task or not student:
            flash("Choose one of your tasks and one of your students.", "bad")
        else:
            try:
                db.run("""INSERT INTO task_assignment (assignee_id, task_id, scheduled_date, start_time,
                              end_time, status) VALUES (%s, %s, %s, %s, %s, 'Scheduled')""",
                       (student["applicant_id"], task["task_id"], f.get("scheduled_date"),
                        f.get("start_time"), f.get("end_time")))
                db.notify(student["applicant_id"],
                          f"New task scheduled for you on {f.get('scheduled_date')}: {task['task_title']}.")
                db.commit()
                flash("Task assigned.", "good")
            except psycopg.errors.UniqueViolation:
                db.rollback()
                flash("This student already has this task.", "bad")
            except psycopg.Error:
                db.rollback()
                flash("Please give a valid date and time slot.", "bad")
        return redirect(url_for("ngo.tasks"))

    if request.method == "POST" and f.get("form") == "status":
        if f.get("status") in ASSIGNMENT_STATUS:
            db.run("""UPDATE task_assignment ta SET status = %s FROM task t
                      WHERE t.task_id = ta.task_id AND t.institution_id = %s
                        AND ta.task_id = %s AND ta.assignee_id = %s""",
                   (f["status"], _iid(), f.get("task_id", type=int), f.get("assignee_id", type=int)))
            db.commit()
            flash("Status updated.", "good")
        return redirect(url_for("ngo.tasks"))

    task_rows = db.all("""
        SELECT t.*, o.title AS opportunity FROM task t
        JOIN opportunity o ON o.institution_id = t.institution_id AND o.opp_num = t.opp_num
        WHERE t.institution_id = %s ORDER BY t.task_id DESC""", (_iid(),))
    assignments = db.all("""
        SELECT ta.*, u.fname, u.lname, t.task_title FROM task_assignment ta
        JOIN task t ON t.task_id = ta.task_id JOIN "user" u ON u.user_id = ta.assignee_id
        WHERE t.institution_id = %s ORDER BY ta.scheduled_date DESC, ta.start_time""", (_iid(),))
    students = db.all("""
        SELECT DISTINCT u.user_id, u.fname, u.lname FROM application a JOIN "user" u ON u.user_id = a.applicant_id
        WHERE a.institution_id = %s AND a.status IN ('Accepted', 'Completed') ORDER BY u.lname""", (_iid(),))
    opps = db.all("SELECT opp_num, title FROM opportunity WHERE institution_id = %s ORDER BY opp_num",
                  (_iid(),))
    return render_template("ngo/tasks.html", tasks=task_rows, assignments=assignments, students=students,
                           opps=opps, task_types=TASK_TYPES, statuses=ASSIGNMENT_STATUS)


# ---------------- timesheets ----------------
@bp.route("/timesheets")
@login_required("ngo")
def timesheets():
    rows = db.all("""
        SELECT ts.*, u.fname, u.lname, o.title,
               (SELECT COUNT(*) FROM timesheet_entry e WHERE e.timesheet_id = ts.timesheet_id) AS days
        FROM timesheet ts JOIN application a ON a.application_id = ts.application_id
        JOIN "user" u ON u.user_id = a.applicant_id
        JOIN opportunity o ON o.institution_id = a.institution_id AND o.opp_num = a.opp_num
        WHERE a.institution_id = %s
        ORDER BY CASE ts.status WHEN 'Submitted' THEN 0 WHEN 'Draft' THEN 1 WHEN 'Signed' THEN 2 ELSE 3 END,
                 u.lname""", (_iid(),))
    return render_template("timesheet_list.html", rows=rows, title="Timesheets",
                           lede="Check each day your students worked, then sign the whole timesheet. "
                                "Signed timesheets go to the CIP office.")


# ---------------- evaluations ----------------
@bp.route("/evaluations", methods=["GET", "POST"])
@login_required("ngo")
def evaluations():
    if request.method == "POST":
        f = request.form
        app_id = f.get("application_id", type=int)
        ok = db.one("""SELECT a.application_id, a.applicant_id, ts.total_hours FROM application a
                       JOIN timesheet ts ON ts.application_id = a.application_id
                       LEFT JOIN evaluation e ON e.application_id = a.application_id
                       WHERE a.application_id = %s AND a.institution_id = %s
                         AND ts.status IN ('Signed', 'Approved') AND e.eval_id IS NULL""", (app_id, _iid()))
        try:
            hours = float(f.get("worked_hours", ""))
        except ValueError:
            hours = -1
        if not ok:
            abort(404)
        if not f.get("eval_report", "").strip() or f.get("overall_satisfaction") not in SATISFACTION \
                or not (0 <= hours < 1000):
            flash("Please write the report, the worked hours and the overall satisfaction.", "bad")
        else:
            eid = db.next_id("evaluation")
            db.run("""INSERT INTO evaluation (eval_id, eval_report, worked_hours, overall_satisfaction,
                          written_by, application_id, validation_status)
                      VALUES (%s, %s, %s, %s, %s, %s, 'Pending')""",
                   (eid, f["eval_report"].strip(), hours, f["overall_satisfaction"], _me(), app_id))
            db.notify(ok["applicant_id"], f"Your evaluation from {g.user['institution_name']} "
                                          "is waiting for validation by the CIP office.")
            db.notify_many(db.aui_staff_of_department(1),
                           f"New evaluation sent by {g.user['institution_name']} - waiting for validation.")
            db.audit(_me(), "CREATE", "evaluation", None, f"eval_id={eid}; application_id={app_id}")
            db.commit()
            flash("Evaluation sent to the CIP office.", "good")
            return redirect(url_for("ngo.evaluations"))

    to_write = db.all("""
        SELECT a.application_id, u.fname, u.lname, o.title, ts.total_hours, ts.status AS timesheet_status
        FROM application a JOIN timesheet ts ON ts.application_id = a.application_id
        JOIN "user" u ON u.user_id = a.applicant_id
        JOIN opportunity o ON o.institution_id = a.institution_id AND o.opp_num = a.opp_num
        LEFT JOIN evaluation e ON e.application_id = a.application_id
        WHERE a.institution_id = %s AND ts.status IN ('Signed', 'Approved') AND e.eval_id IS NULL
        ORDER BY u.lname""", (_iid(),))
    written = db.all("""
        SELECT e.*, u.fname, u.lname, o.title, w.fname AS writer_fname, w.lname AS writer_lname
        FROM evaluation e JOIN application a ON a.application_id = e.application_id
        JOIN "user" u ON u.user_id = a.applicant_id
        JOIN "user" w ON w.user_id = e.written_by
        JOIN opportunity o ON o.institution_id = a.institution_id AND o.opp_num = a.opp_num
        WHERE a.institution_id = %s ORDER BY e.eval_id DESC""", (_iid(),))
    return render_template("ngo/evaluations.html", to_write=to_write, written=written,
                           satisfaction=SATISFACTION)


# ---------------- issues ----------------
@bp.route("/issues", methods=["GET", "POST"])
@login_required("ngo")
def issues():
    if request.method == "POST":
        issue = db.one("""SELECT r.issue_id, r.issue_title, r.issue_status, r.reported_by FROM issue_report r
                          JOIN task t ON t.task_id = r.task_id
                          WHERE r.issue_id = %s AND t.institution_id = %s""",
                       (request.form.get("issue_id", type=int), _iid()))
        if not issue:
            abort(404)
        message = request.form.get("reply_message", "").strip()
        new_status = request.form.get("issue_status")
        if message:
            db.run("LOCK TABLE issue_reply IN EXCLUSIVE MODE")
            num = db.value("SELECT COALESCE(MAX(reply_number), 0) + 1 FROM issue_reply WHERE issue_id = %s",
                           (issue["issue_id"],))
            db.run("""INSERT INTO issue_reply (reply_number, issue_id, reply_message, replied_by)
                      VALUES (%s, %s, %s, %s)""", (num, issue["issue_id"], message, _me()))
            db.notify(issue["reported_by"],
                      f"There is a new reply on your issue report '{issue['issue_title']}'.")
        if new_status in ("Open", "In Progress", "Resolved") and new_status != issue["issue_status"]:
            db.run("UPDATE issue_report SET issue_status = %s WHERE issue_id = %s",
                   (new_status, issue["issue_id"]))
            db.audit(_me(), "UPDATE", "issue_report", f"issue_status={issue['issue_status']}",
                     f"issue_status={new_status}")
        db.commit()
        flash("Issue updated.", "good")
        return redirect(url_for("ngo.issues"))
    rows = issues_with_replies("t.institution_id = %s", (_iid(),))
    return render_template("ngo/issues.html", issues=rows)
