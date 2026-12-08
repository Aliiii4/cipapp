"""Database access with psycopg (PostgreSQL).

The schema comes unchanged from database/cip_app_design.sql.
Every request opens one connection; the connection is closed at the end of the request.
"""
import os

import psycopg
from psycopg.rows import dict_row
from flask import g


def database_url():
    # Vercel / Neon set DATABASE_URL (or POSTGRES_URL). Locally the default is the
    # same database the course scripts use: dbname=cipapp
    return (os.environ.get("DATABASE_URL")
            or os.environ.get("POSTGRES_URL")
            or "dbname=cipapp")


def conn():
    if "db" not in g:
        g.db = psycopg.connect(database_url(), row_factory=dict_row)
    return g.db


def close(exc=None):
    c = g.pop("db", None)
    if c is not None:
        try:
            c.rollback()   # anything not committed explicitly is dropped
        finally:
            c.close()


def all(sql, params=None):
    with conn().cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def one(sql, params=None):
    with conn().cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchone()


def value(sql, params=None):
    row = one(sql, params)
    return None if row is None else next(iter(row.values()))


def run(sql, params=None):
    with conn().cursor() as cur:
        cur.execute(sql, params)
        return cur.rowcount


def commit():
    conn().commit()


def rollback():
    conn().rollback()


# The sample data inserts explicit ids, so the SERIAL sequences of those tables still
# start at 1. To keep the database exactly as designed (no ALTER / setval), new rows get
# the next id computed from the table itself, under a lock so two requests can't collide.
_ID_COLUMNS = {
    '"user"': "user_id", "department": "dep_id", "skills": "skill_id",
    "category": "category_id", "contact_person": "contact_id",
    "institution": "institution_id", "certification": "certif_id",
    "application": "application_id", "timesheet": "timesheet_id",
    "evaluation": "eval_id", "course_access_grant": "grant_id", "task": "task_id",
    "issue_report": "issue_id", "conversation": "conv_id",
}


def next_id(table):
    column = _ID_COLUMNS[table]
    run(f"LOCK TABLE {table} IN EXCLUSIVE MODE")
    return value(f"SELECT COALESCE(MAX({column}), 0) + 1 AS n FROM {table}")


def audit(user_id, action, entity_type, old_value=None, new_value=None):
    run("""INSERT INTO audit_log (action, entity_type, old_value, new_value, user_id)
           VALUES (%s, %s, %s, %s, %s)""",
        (action, entity_type, old_value, new_value, user_id))


def notify(user_id, content):
    run("INSERT INTO notification (user_id, notif_content) VALUES (%s, %s)",
        (user_id, content))


def notify_many(user_ids, content):
    for uid in {u for u in user_ids if u}:
        notify(uid, content)


def staff_of_institution(institution_id):
    return [r["user_id"] for r in all(
        "SELECT user_id FROM institution_staff WHERE institution_id = %s",
        (institution_id,))]


def aui_staff_of_department(dep_id):
    return [r["user_id"] for r in all(
        "SELECT user_id FROM aui_staff WHERE dep_id = %s", (dep_id,))]


HOURS_SQL = "COALESCE(SUM(EXTRACT(EPOCH FROM (end_time - start_time)) / 3600), 0)"


def recompute_timesheet_hours(timesheet_id):
    run(f"""UPDATE timesheet SET total_hours =
              (SELECT {HOURS_SQL} FROM timesheet_entry WHERE timesheet_id = %s)
            WHERE timesheet_id = %s""", (timesheet_id, timesheet_id))


def ensure_timesheet(application_id):
    ts = one("SELECT timesheet_id FROM timesheet WHERE application_id = %s",
             (application_id,))
    if ts:
        return ts["timesheet_id"]
    tid = next_id("timesheet")
    run("""INSERT INTO timesheet (timesheet_id, total_hours, status, application_id)
           VALUES (%s, 0, 'Draft', %s)""", (tid, application_id))
    return tid
