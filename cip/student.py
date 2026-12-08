"""Student area: follow the CIP process step by step."""
from flask import Blueprint, current_app, flash, g, redirect, render_template, request, url_for

from . import db, queries
from .auth import login_required

bp = Blueprint("student", __name__, url_prefix="/student")

APPLICATIONS_SQL = """
    SELECT a.application_id, a.status, a.decision, a.decided_at, a.institution_id, a.opp_num,
           o.title, o.semester, o.mode, i.name AS institution,
           ts.timesheet_id, ts.status AS timesheet_status, ts.total_hours,
           e.eval_id, e.validation_status, e.overall_satisfaction
    FROM application a
    JOIN opportunity o ON o.institution_id = a.institution_id AND o.opp_num = a.opp_num
    JOIN institution i ON i.institution_id = a.institution_id
    LEFT JOIN timesheet ts ON ts.application_id = a.application_id
    LEFT JOIN evaluation e ON e.application_id = a.application_id
    WHERE a.applicant_id = %s
    ORDER BY a.application_id DESC
"""


def _me():
    return g.user["user_id"]


@bp.route("/")
@login_required("student")
def dashboard():
    min_hours = current_app.config["MIN_HOURS"]
    apps = db.all(APPLICATIONS_SQL, (_me(),))
    hours = queries.student_hours(_me())
    grant = db.one("""SELECT g.*, r.fname AS registrar_fname, r.lname AS registrar_lname
                      FROM course_access_grant g LEFT JOIN "user" r ON r.user_id = g.processed_by
                      WHERE g.grantee_id = %s ORDER BY g.requested_at DESC LIMIT 1""", (_me(),))
    task_count = db.value("SELECT COUNT(*) FROM task_assignment WHERE assignee_id = %s", (_me(),))

    active = [a for a in apps if a["status"] in ("Accepted", "Completed")]
    applied = [a for a in apps if a["status"] in ("Pending", "Accepted", "Completed")]
    logged, approved = float(hours["logged"]), float(hours["approved"])
    sheets = [a["timesheet_status"] for a in active if a["timesheet_status"]]
    evals = [a["validation_status"] for a in active if a["eval_id"]]

    def state(done, started=False):
        return "done" if done else ("current" if started else "todo")

    steps = [
        {"title": "Choose a CIP-certified NGO",
         "text": "Browse the NGOs certified by the CIP office (location, contact, field, activities) and apply to an opportunity.",
         "state": state(bool(applied), True),
         "link": ("Browse opportunities", url_for("student.opportunities"))},
        {"title": "Agree on your tasks with the NGO",
         "text": "Once the NGO accepts you, it plans the tasks you will do. "
                 f"You have {task_count} task(s) assigned.",
         "state": state(bool(active) and task_count > 0, bool(applied)),
         "link": ("My tasks", url_for("student.tasks"))},
        {"title": f"Complete at least {min_hours:g} hours of fieldwork",
         "text": f"Your timesheet records each day you work; the NGO checks and signs it. "
                 f"{logged:g} hour(s) logged so far.",
         "state": state(logged >= min_hours, bool(active)),
         "progress": min(100, round(100 * logged / min_hours)) if min_hours else 100},
        {"title": "NGO signs the whole timesheet, CIP office approves it",
         "text": "Submit your timesheet when you finish. The NGO signs it and sends it to the CIP office. "
                 f"{approved:g} approved hour(s).",
         "state": state(approved >= min_hours, any(s in ("Submitted", "Signed", "Approved") for s in sheets))},
        {"title": "NGO sends your evaluation sheet",
         "text": "The NGO evaluates your work; the CIP office validates it. It is part of your CIP grade.",
         "state": state("Validated" in evals, bool(evals))},
        {"title": "Registrar gives you access to add CIP",
         "text": "When the hours are complete, the CIP office informs the Registrar, who lets you add the "
                 "course on the AUI website.",
         "state": state(bool(grant and grant["grant_status"] == "Granted"), bool(grant))},
        {"title": "Final report and round table",
         "text": "Write your final fieldwork report and present it at a round table with professors and CIP "
                 "officers: what you did, the value you added and what you learned. Both count in your grade.",
         "state": "current" if grant and grant["grant_status"] == "Granted" else "todo"},
    ]
    return render_template("student/dashboard.html", steps=steps, apps=apps, hours=hours,
                           grant=grant, logged=logged, approved=approved)


@bp.route("/opportunities")
@login_required("student")
def opportunities():
    show_all = request.args.get("all") == "1"
    where = "TRUE" if show_all else \
        "i.verification_status = 'Verified' AND i.accepts_volunteers"
    opps = queries.opportunities(where)
    if not show_all:
        opps = [o for o in opps if o["is_certified"]]
    mine = {r["skill_id"] for r in db.all(
        "SELECT skill_id FROM student_skill WHERE user_id = %s", (_me(),))}
    applied = {(r["institution_id"], r["opp_num"]): r["status"] for r in db.all(
        "SELECT institution_id, opp_num, status FROM application WHERE applicant_id = %s",
        (_me(),))}
    for o in opps:
        for s in o["skills"]:
            s["has"] = s["skill_id"] in mine
        o["match"] = sum(1 for s in o["skills"] if s["has"] and s["is_mandatory"])
        o["mandatory"] = sum(1 for s in o["skills"] if s["is_mandatory"])
        o["my_status"] = applied.get((o["institution_id"], o["opp_num"]))
        o["full"] = o["seats_taken"] >= o["capacity"]
    opps.sort(key=lambda o: (-o["match"], o["institution"]))
    return render_template("student/opportunities.html", opps=opps, show_all=show_all,
                           has_skills=bool(mine))


@bp.route("/apply", methods=["POST"])
@login_required("student")
def apply():
    iid = request.form.get("institution_id", type=int)
    num = request.form.get("opp_num", type=int)
    opp = queries.opportunities("o.institution_id = %s AND o.opp_num = %s", (iid, num))
    if not opp:
        flash("This opportunity does not exist.", "bad")
        return redirect(url_for("student.opportunities"))
    opp = opp[0]
    already = db.value("""SELECT COUNT(*) FROM application WHERE applicant_id = %s
                          AND institution_id = %s AND opp_num = %s
                          AND status IN ('Pending', 'Accepted', 'Completed')""", (_me(), iid, num))
    if not opp["is_certified"]:
        flash("This opportunity is not certified by the CIP office for the moment.", "bad")
    elif already:
        flash("You already applied to this opportunity.", "warn")
    elif opp["seats_taken"] >= opp["capacity"]:
        flash("This opportunity is full.", "bad")
    else:
        app_id = db.next_id("application")
        db.run("""INSERT INTO application (application_id, applicant_id, status, opp_num, institution_id)
                  VALUES (%s, %s, 'Pending', %s, %s)""", (app_id, _me(), num, iid))
        name = f"{g.user['fname']} {g.user['lname']}"
        db.notify_many(db.staff_of_institution(iid),
                       f"New application received from {name} for {opp['title']}.")
        db.notify(_me(), f"Your application to {opp['title']} ({opp['institution']}) was sent. "
                         "The NGO will contact you to agree on your tasks.")
        db.audit(_me(), "CREATE", "application", None,
                 f"applicant_id={_me()}; institution_id={iid}; opp_num={num}")
        db.commit()
        flash(f"Application sent to {opp['institution']}.", "good")
        return redirect(url_for("student.applications"))
    return redirect(url_for("student.opportunities"))


@bp.route("/applications")
@login_required("student")
def applications():
    apps = db.all(APPLICATIONS_SQL, (_me(),))
    return render_template("student/applications.html", apps=apps)


@bp.route("/applications/<int:app_id>/withdraw", methods=["POST"])
@login_required("student")
def withdraw(app_id):
    n = db.run("""UPDATE application SET status = 'Withdrawn'
                  WHERE application_id = %s AND applicant_id = %s AND status = 'Pending'""",
               (app_id, _me()))
    if n:
        db.audit(_me(), "UPDATE", "application", "status=Pending", "status=Withdrawn")
        db.commit()
        flash("Application withdrawn.", "info")
    return redirect(url_for("student.applications"))


@bp.route("/applications/<int:app_id>/timesheet", methods=["POST"])
@login_required("student")
def get_timesheet(app_id):
    """Get a blank timesheet from the CIP office for an accepted placement."""
    a = db.one("""SELECT application_id FROM application WHERE application_id = %s
                  AND applicant_id = %s AND status IN ('Accepted', 'Completed')""", (app_id, _me()))
    if not a:
        flash("You can get a timesheet only for an accepted placement.", "bad")
        return redirect(url_for("student.applications"))
    tid = db.ensure_timesheet(app_id)
    db.commit()
    return redirect(url_for("timesheets.view", timesheet_id=tid))


@bp.route("/tasks", methods=["GET", "POST"])
@login_required("student")
def tasks():
    if request.method == "POST":  # report an issue on one of my tasks
        task_id = request.form.get("task_id", type=int)
        title = request.form.get("issue_title", "").strip()
        desc = request.form.get("issue_description", "").strip()
        severity = request.form.get("severity")
        url = request.form.get("issue_attachment_url", "").strip() or None
        task = db.one("""SELECT t.task_id, t.task_title, t.created_by FROM task t
                         JOIN task_assignment ta ON ta.task_id = t.task_id
                         WHERE t.task_id = %s AND ta.assignee_id = %s""", (task_id, _me()))
        if not task or not title or not desc or severity not in ("Low", "Medium", "High"):
            flash("Please choose one of your tasks and fill in the title, description and severity.", "bad")
        elif url and not url.startswith(("http://", "https://")):
            flash("The attachment link must start with http:// or https://", "bad")
        else:
            iid = db.next_id("issue_report")
            db.run("""INSERT INTO issue_report (issue_id, issue_title, issue_description, severity,
                          issue_status, issue_attachment_url, reported_by, task_id)
                      VALUES (%s, %s, %s, %s, 'Open', %s, %s, %s)""",
                   (iid, title, desc, severity, url, _me(), task_id))
            db.notify(task["created_by"],
                      f"New issue reported by {g.user['fname']} {g.user['lname']}: {title}.")
            db.audit(_me(), "CREATE", "issue_report", None, f"issue_id={iid}; severity={severity}")
            db.commit()
            flash("Issue reported. The NGO will answer here.", "good")
            return redirect(url_for("student.tasks"))

    assignments = db.all("""
        SELECT ta.*, t.task_title, t.task_description, t.task_type, t.task_estimated_hours,
               t.task_location, t.task_deadline, i.name AS institution, o.title AS opportunity
        FROM task_assignment ta
        JOIN task t ON t.task_id = ta.task_id
        JOIN opportunity o ON o.institution_id = t.institution_id AND o.opp_num = t.opp_num
        JOIN institution i ON i.institution_id = t.institution_id
        WHERE ta.assignee_id = %s
        ORDER BY ta.scheduled_date DESC, ta.start_time""", (_me(),))
    issues = issues_with_replies("r.reported_by = %s", (_me(),))
    return render_template("student/tasks.html", assignments=assignments, issues=issues)


def issues_with_replies(where, params):
    issues = db.all(f"""
        SELECT r.*, t.task_title, u.fname, u.lname, i.name AS institution
        FROM issue_report r
        JOIN task t ON t.task_id = r.task_id
        JOIN institution i ON i.institution_id = t.institution_id
        JOIN "user" u ON u.user_id = r.reported_by
        WHERE {where}
        ORDER BY (r.issue_status = 'Resolved'), r.issue_report_created_at DESC""", params)
    if issues:
        replies = db.all("""
            SELECT p.*, u.fname, u.lname FROM issue_reply p JOIN "user" u ON u.user_id = p.replied_by
            WHERE p.issue_id = ANY(%s) ORDER BY p.issue_id, p.reply_number""",
                         ([i["issue_id"] for i in issues],))
        for i in issues:
            i["replies"] = [p for p in replies if p["issue_id"] == i["issue_id"]]
    return issues


@bp.route("/skills", methods=["GET", "POST"])
@login_required("student")
def skills():
    if request.method == "POST":
        skill_id = request.form.get("skill_id", type=int)
        if request.form.get("action") == "remove":
            db.run("DELETE FROM student_skill WHERE user_id = %s AND skill_id = %s", (_me(), skill_id))
            flash("Skill removed.", "info")
        else:
            level = request.form.get("level")
            if level not in ("Beginner", "Intermediate", "Advanced", "Native") or not skill_id:
                flash("Choose a skill and a level.", "bad")
                return redirect(url_for("student.skills"))
            db.run("""INSERT INTO student_skill (user_id, skill_id, level) VALUES (%s, %s, %s)
                      ON CONFLICT (user_id, skill_id) DO UPDATE SET level = EXCLUDED.level""",
                   (_me(), skill_id, level))
            flash("Skill saved.", "good")
        db.commit()
        return redirect(url_for("student.skills"))
    mine = db.all("""SELECT s.skill_id, s.skill_name, ss.level FROM student_skill ss
                     JOIN skills s ON s.skill_id = ss.skill_id WHERE ss.user_id = %s
                     ORDER BY s.skill_name""", (_me(),))
    return render_template("student/skills.html", mine=mine, skills=queries.all_skills())
