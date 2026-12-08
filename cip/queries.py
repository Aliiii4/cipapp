"""Queries shared by several pages."""
from collections import defaultdict

from . import db

# An opportunity counts as certified for CIP when its latest certification is
# 'Approved' and still valid today.
OPPORTUNITY_SQL = """
    SELECT o.institution_id, o.opp_num, o.title, o.description, o.location, o.mode,
           o.capacity, o.semester, i.name AS institution, i.address,
           i.verification_status, c.category_name,
           ce.certif_status, ce.valid_until, ce.decision_date,
           COALESCE(ce.certif_status = 'Approved' AND ce.valid_until >= CURRENT_DATE, FALSE)
               AS is_certified,
           (SELECT COUNT(*) FROM application a
             WHERE a.institution_id = o.institution_id AND a.opp_num = o.opp_num
               AND a.status IN ('Accepted', 'Completed')) AS seats_taken,
           (SELECT COUNT(*) FROM application a
             WHERE a.institution_id = o.institution_id AND a.opp_num = o.opp_num
               AND a.status = 'Pending') AS pending_count
    FROM opportunity o
    JOIN institution i ON i.institution_id = o.institution_id
    JOIN category c ON c.category_id = i.category_id
    LEFT JOIN LATERAL (
        SELECT certif_status, valid_until, decision_date
        FROM certification x
        WHERE x.institution_id = o.institution_id AND x.opp_num = o.opp_num
        ORDER BY x.decision_date DESC, x.certif_id DESC
        LIMIT 1) ce ON TRUE
"""


def opportunities(where="TRUE", params=None, order="i.name, o.opp_num"):
    rows = db.all(f"{OPPORTUNITY_SQL} WHERE {where} ORDER BY {order}", params)
    attach_skills(rows)
    return rows


def attach_skills(opps):
    """Add opp['skills'] = [{skill_id, skill_name, is_mandatory}, ...] to each opportunity."""
    if not opps:
        return
    ids = list({o["institution_id"] for o in opps})
    rows = db.all("""
        SELECT os.institution_id, os.opp_num, os.skill_id, s.skill_name, os.is_mandatory
        FROM opportunity_skill os JOIN skills s ON s.skill_id = os.skill_id
        WHERE os.institution_id = ANY(%s)
        ORDER BY os.is_mandatory DESC NULLS LAST, s.skill_name""", (ids,))
    by_opp = defaultdict(list)
    for r in rows:
        by_opp[(r["institution_id"], r["opp_num"])].append(r)
    for o in opps:
        o["skills"] = by_opp[(o["institution_id"], o["opp_num"])]


def all_skills():
    return db.all("SELECT skill_id, skill_name FROM skills ORDER BY skill_name")


def categories():
    return db.all("SELECT category_id, category_name FROM category ORDER BY category_name")


def student_hours(student_id):
    """Logged hours (every timesheet) and approved hours (timesheets approved by the CIP office)."""
    return db.one("""
        SELECT COALESCE(SUM(ts.total_hours), 0) AS logged,
               COALESCE(SUM(ts.total_hours) FILTER (WHERE ts.status = 'Approved'), 0) AS approved
        FROM application a JOIN timesheet ts ON ts.application_id = a.application_id
        WHERE a.applicant_id = %s""", (student_id,))


# Progress of every student through the CIP process (CIP office, faculty, registrar).
STUDENT_PROGRESS_SQL = """
    SELECT s.user_id, u.fname, u.lname, u.email, s.university_id, s.major, s.year_status,
           STRING_AGG(DISTINCT i.name, ', ') AS placements,
           COUNT(a.application_id) AS placements_count,
           COALESCE(SUM(ts.total_hours), 0) AS logged_hours,
           COALESCE(SUM(ts.total_hours) FILTER (WHERE ts.status = 'Approved'), 0) AS approved_hours,
           STRING_AGG(DISTINCT ts.status, ', ') AS timesheet_status,
           COUNT(e.eval_id) AS evaluations,
           COUNT(e.eval_id) FILTER (WHERE e.validation_status = 'Validated') AS validated_evaluations,
           (SELECT COUNT(*) FROM application p
             WHERE p.applicant_id = s.user_id AND p.status = 'Pending') AS pending_applications,
           (SELECT g.grant_status FROM course_access_grant g
             WHERE g.grantee_id = s.user_id
             ORDER BY g.requested_at DESC LIMIT 1) AS grant_status
    FROM student s
    JOIN "user" u ON u.user_id = s.user_id
    LEFT JOIN application a ON a.applicant_id = s.user_id AND a.status IN ('Accepted', 'Completed')
    LEFT JOIN institution i ON i.institution_id = a.institution_id
    LEFT JOIN timesheet ts ON ts.application_id = a.application_id
    LEFT JOIN evaluation e ON e.application_id = a.application_id
    {where}
    GROUP BY s.user_id, u.fname, u.lname, u.email, s.university_id, s.major, s.year_status
    ORDER BY u.lname, u.fname
"""


def student_progress(where="", params=None, min_hours=60):
    rows = db.all(STUDENT_PROGRESS_SQL.format(where=where), params)
    for r in rows:
        r["stage"] = stage_of(r, min_hours)
        r["eligible"] = (float(r["approved_hours"]) >= min_hours
                         and r["validated_evaluations"] > 0)
    return rows


def stage_of(r, min_hours):
    if r["grant_status"] == "Granted":
        return ("Course access granted", "good")
    if r["grant_status"] == "Pending":
        return ("Waiting for the Registrar", "warn")
    if r["placements_count"] == 0:
        if r["pending_applications"]:
            return ("Application pending", "warn")
        return ("Choosing an NGO", "neutral")
    if float(r["approved_hours"]) >= min_hours and r["validated_evaluations"]:
        return ("Eligible - inform the Registrar", "info")
    if float(r["logged_hours"]) < min_hours:
        return ("Doing fieldwork", "warn")
    return ("Waiting for signatures / evaluation", "warn")
