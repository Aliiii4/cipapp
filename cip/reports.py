"""Reports: the 24 project queries (cip_app_queries_updated.sql / cip_python scripts Q1-Q24).

Q2, Q4 and Q5 take a parameter, like the interactive Python scripts did.
"""
from flask import Blueprint, abort, current_app, render_template, request

from . import db
from .auth import login_required

bp = Blueprint("reports", __name__, url_prefix="/reports")

# (number, audience, title, objective, sql, parameter)  parameter = (name, label, default) or None
QUERIES = [
    (1, "Student", "Verified institutions and their certified opportunities",
     "A student browses VERIFIED institutions by category.",
     """SELECT c.category_name, i.name AS institution, o.title AS opportunity
FROM institution i
INNER JOIN category c ON c.category_id = i.category_id
INNER JOIN opportunity o ON o.institution_id = i.institution_id
INNER JOIN certification ce
    ON ce.institution_id = o.institution_id
    AND ce.opp_num = o.opp_num
WHERE i.verification_status = 'Verified'
AND i.accepts_volunteers = TRUE
AND ce.certif_status = 'Approved'
AND ce.valid_until >= CURRENT_DATE;""", None),

    (2, "Student", "Details of the opportunities of one institution",
     "Show title, description, location, mode, capacity, semester, required skills and the contact "
     "of each opportunity of an institution.",
     """SELECT o.opp_num, o.title, o.description, o.location,
       o.mode, o.capacity, o.semester,
       sk.skill_name, os.is_mandatory,
       cp.contact_name, cp.contact_title,
       cp.contact_phone, cp.contact_email
FROM institution i
INNER JOIN contact_person cp ON cp.contact_id = i.contact_id
INNER JOIN opportunity o
    ON o.institution_id = i.institution_id
INNER JOIN opportunity_skill os
    ON os.institution_id = o.institution_id
    AND os.opp_num = o.opp_num
INNER JOIN skills sk ON sk.skill_id = os.skill_id
WHERE i.name ILIKE %(p)s;""", ("p", "Part of the institution name", "Association Ifrane Environnement")),

    (3, "Student", "Tasks expected for each opportunity",
     "List the tasks (type, estimated hours, location or deadline) of every opportunity.",
     """SELECT i.name AS institution, o.title AS opportunity,
       t.task_title, t.task_type,
       t.task_estimated_hours, t.task_location, t.task_deadline
FROM task t
INNER JOIN opportunity o
    ON o.institution_id = t.institution_id
    AND o.opp_num = t.opp_num
INNER JOIN institution i
    ON i.institution_id = o.institution_id;""", None),

    (4, "Student", "Opportunities matching a student's skills",
     "Recommend to a student the certified opportunities for which they have a required skill.",
     """SELECT i.name AS institution, o.title, o.mode,
       sk.skill_name
FROM student_skill ss
INNER JOIN opportunity_skill os
    ON os.skill_id = ss.skill_id
INNER JOIN opportunity o
    ON o.institution_id = os.institution_id
    AND o.opp_num = os.opp_num
INNER JOIN institution i
    ON i.institution_id = o.institution_id
INNER JOIN certification ce
    ON ce.institution_id = o.institution_id
    AND ce.opp_num = o.opp_num
INNER JOIN skills sk ON sk.skill_id = ss.skill_id
WHERE ss.user_id = %(p)s
AND os.is_mandatory = TRUE
AND ce.certif_status = 'Approved'
AND ce.valid_until >= CURRENT_DATE;""", ("p", "Student id (e.g. 19 = Ismail Tahiri)", "19")),

    (5, "Institution staff", "Pending applications to accept",
     "The institution staff sees the applications waiting for a decision, with the student skills.",
     """SELECT a.application_id, u.fname, u.lname,
       st.major, o.title, sk.skill_name
FROM application a
INNER JOIN opportunity o
    ON o.institution_id = a.institution_id
    AND o.opp_num = a.opp_num
INNER JOIN student st ON st.user_id = a.applicant_id
INNER JOIN "user" u ON u.user_id = a.applicant_id
INNER JOIN student_skill ss ON ss.user_id = a.applicant_id
INNER JOIN skills sk ON sk.skill_id = ss.skill_id
WHERE a.status = 'Pending'
AND a.institution_id = %(p)s;""", ("p", "Institution id (e.g. 5 = Fondation du Cedre)", "5")),

    (6, "Institution staff", "Weekly schedule of dispatched tasks",
     "View each volunteer's scheduled tasks (date, time slot, status) to dispatch work through the week.",
     """SELECT ta.scheduled_date, ta.start_time, ta.end_time,
       u.fname, u.lname, t.task_title, t.task_type, ta.status
FROM task_assignment ta
INNER JOIN task t ON t.task_id = ta.task_id
INNER JOIN "user" u ON u.user_id = ta.assignee_id;""", None),

    (7, "Student / Institution", "Issue reports with their replies",
     "Display reported issues, their status and individual replies.",
     """SELECT r.issue_id, u.fname, u.lname,
       t.task_title, r.severity, r.issue_status,
       p.reply_message, p.reply_created_at
FROM issue_report r
INNER JOIN "user" u ON u.user_id = r.reported_by
INNER JOIN task t ON t.task_id = r.task_id
INNER JOIN issue_reply p ON p.issue_id = r.issue_id;""", None),

    (8, "AUI staff", "Evaluation records and validator information",
     "View student evaluations, their worked hours, requirement status (computed from the worked hours, "
     "it is no longer stored) and validator.",
     """SELECT u.fname, u.lname, i.name AS institution,
       e.overall_satisfaction, e.worked_hours,
       CASE WHEN e.worked_hours >= 30 THEN 'Fulfilled'
            ELSE 'Not fulfilled' END AS fieldwork_requirement_status,
       e.validation_status,
       v.fname AS validator_fname,
       v.lname AS validator_lname
FROM evaluation e
INNER JOIN application a ON a.application_id = e.application_id
INNER JOIN "user" u ON u.user_id = a.applicant_id
INNER JOIN institution i ON i.institution_id = a.institution_id
INNER JOIN "user" v ON v.user_id = e.validated_by;""", None),

    (9, "AUI staff", "Institutions not yet verified",
     "List institutions whose verification status is not 'Verified'.",
     """SELECT institution_id, name, verification_status
FROM institution
WHERE verification_status NOT IN ('Verified');""", None),

    (10, "Institution staff", "Opportunities that have no application yet",
     "Find opportunities that nobody applied to yet (LEFT JOIN, keep rows where the application is NULL).",
     """SELECT i.name AS institution, o.title AS opportunity
FROM opportunity o
INNER JOIN institution i ON i.institution_id = o.institution_id
LEFT JOIN application a
    ON a.institution_id = o.institution_id
    AND a.opp_num = o.opp_num
WHERE a.application_id IS NULL;""", None),

    (11, "Institution staff", "Students who have no task assigned yet",
     "Find volunteers who have no scheduled work (anti-join with NOT EXISTS).",
     """SELECT u.fname, u.lname, s.major
FROM student s
INNER JOIN "user" u ON u.user_id = s.user_id
WHERE NOT EXISTS (SELECT 1
                  FROM task_assignment ta
                  WHERE ta.assignee_id = s.user_id);""", None),

    (12, "AUI staff", "Students with their account information",
     "Show each student with name and email (NATURAL JOIN on their common column user_id).",
     """SELECT user_id, fname, lname, email, university_id, major
FROM student NATURAL JOIN "user";""", None),

    (13, "AUI staff", "Skills that students have AND that opportunities require",
     "Find the skills that appear in both tables (INTERSECT).",
     """SELECT skill_id FROM student_skill
INTERSECT
SELECT skill_id FROM opportunity_skill
ORDER BY 1;""", None),

    (14, "AUI staff", "Skills that students have but no opportunity requires",
     "Skills in student_skill minus skills in opportunity_skill (EXCEPT).",
     """SELECT skill_id FROM student_skill
EXCEPT
SELECT skill_id FROM opportunity_skill;""", None),

    (15, "Institution staff", "Students who are working or who reported an issue",
     "Students who have a task assignment OR an issue report, without duplicates (UNION).",
     """SELECT u.fname AS first_name, u.lname AS last_name
FROM "user" u
INNER JOIN task_assignment ta ON ta.assignee_id = u.user_id
UNION
SELECT u.fname, u.lname
FROM "user" u
INNER JOIN issue_report r ON r.reported_by = u.user_id
ORDER BY 2, 1;""", None),

    (16, "AUI staff", "Number of students in the application",
     "Count how many students are registered (COUNT).",
     """SELECT COUNT(*) AS nb_students
FROM student;""", None),

    (17, "AUI staff", "Number of students per major",
     "Count the students of each major (COUNT with GROUP BY).",
     """SELECT major, COUNT(*) AS nb_students
FROM student
GROUP BY major
ORDER BY nb_students DESC, major;""", None),

    (18, "Institution staff", "Number of applications per status",
     "Count how many applications are pending, accepted, rejected, etc. (COUNT with GROUP BY).",
     """SELECT status, COUNT(*) AS nb_applications
FROM application
GROUP BY status
ORDER BY nb_applications DESC;""", None),

    (19, "Institution staff", "Total estimated hours of tasks per institution",
     "Add up the estimated hours of all the tasks of each institution (SUM with GROUP BY).",
     """SELECT i.name AS institution,
       COUNT(*) AS nb_tasks,
       SUM(t.task_estimated_hours) AS total_estimated_hours
FROM task t
INNER JOIN institution i ON i.institution_id = t.institution_id
GROUP BY i.name
ORDER BY total_estimated_hours DESC;""", None),

    (20, "AUI staff", "Average worked hours of the evaluated students",
     "Average of the hours worked in the evaluations (AVG).",
     """SELECT AVG(worked_hours) AS avg_worked_hours
FROM evaluation;""", None),

    (21, "Institution staff", "Capacity of the opportunities: largest, smallest and average",
     "Find the maximum, minimum and average capacity among all opportunities (MAX, MIN, AVG).",
     """SELECT MAX(capacity) AS max_capacity,
       MIN(capacity) AS min_capacity,
       AVG(capacity) AS avg_capacity
FROM opportunity;""", None),

    (22, "AUI staff", "Timesheet hours per institution",
     "For each institution, the number of timesheets and the total, average, largest and smallest "
     "number of hours (COUNT, SUM, AVG, MAX, MIN with GROUP BY).",
     """SELECT i.name AS institution,
       COUNT(*) AS nb_timesheets,
       SUM(ts.total_hours) AS total_hours,
       AVG(ts.total_hours) AS avg_hours,
       MAX(ts.total_hours) AS max_hours,
       MIN(ts.total_hours) AS min_hours
FROM timesheet ts
INNER JOIN application a ON a.application_id = ts.application_id
INNER JOIN institution i ON i.institution_id = a.institution_id
GROUP BY i.name
ORDER BY total_hours DESC;""", None),

    (23, "AUI staff", "Number of opportunities per institution",
     "Count the opportunities offered by each institution (COUNT with GROUP BY).",
     """SELECT i.name AS institution, COUNT(*) AS nb_opportunities
FROM institution i
INNER JOIN opportunity o ON o.institution_id = i.institution_id
GROUP BY i.name
ORDER BY nb_opportunities DESC, i.name;""", None),

    (24, "AUI staff", "Shortest and longest task of the platform",
     "Find the smallest and the largest estimated duration of a task (MIN, MAX).",
     """SELECT MIN(task_estimated_hours) AS shortest_task_hours,
       MAX(task_estimated_hours) AS longest_task_hours
FROM task;""", None),
]


@bp.route("/")
@login_required("cip", "registrar", "faculty", "ngo")
def index():
    return render_template("reports/index.html", queries=QUERIES)


@bp.route("/<int:number>")
@login_required("cip", "registrar", "faculty", "ngo")
def run(number):
    if not 1 <= number <= len(QUERIES):
        abort(404)
    num, audience, title, objective, sql, param = QUERIES[number - 1]
    value = None
    params = None
    if param:
        name, label, default = param
        value = request.args.get(name, default).strip()
        if number in (4, 5):
            if not value.isdigit():
                value = default
            params = {name: int(value)}
        else:
            params = {name: f"%{value}%"}
    with db.conn().cursor() as cur:
        cur.execute(sql, params)
        rows = cur.fetchall()
        heads = [c.name for c in cur.description]
    return render_template("reports/run.html", q=QUERIES[number - 1], rows=rows, heads=heads,
                           value=value, prev=number - 1 if number > 1 else None,
                           next=number + 1 if number < len(QUERIES) else None)
