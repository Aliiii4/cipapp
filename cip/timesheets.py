"""Timesheets, shared by the three parties of the process.

Draft      -> the student (and the NGO) record each day worked
Submitted  -> the student finished; the NGO checks every day
Signed     -> the NGO signed the whole timesheet; it goes to the CIP office
Approved   -> the CIP office approved the hours (the placement becomes Completed)
"""
from datetime import datetime

import psycopg
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from . import db
from .auth import login_required

bp = Blueprint("timesheets", __name__, url_prefix="/timesheets")


def _load(timesheet_id):
    ts = db.one("""
        SELECT ts.*, a.applicant_id, a.institution_id, a.opp_num, a.status AS application_status,
               u.fname, u.lname, st.university_id, st.major, o.title, i.name AS institution,
               sg.fname AS signer_fname, sg.lname AS signer_lname
        FROM timesheet ts
        JOIN application a ON a.application_id = ts.application_id
        JOIN "user" u ON u.user_id = a.applicant_id
        JOIN student st ON st.user_id = a.applicant_id
        JOIN opportunity o ON o.institution_id = a.institution_id AND o.opp_num = a.opp_num
        JOIN institution i ON i.institution_id = a.institution_id
        LEFT JOIN "user" sg ON sg.user_id = ts.signed_by
        WHERE ts.timesheet_id = %s""", (timesheet_id,))
    if not ts:
        abort(404)
    u = g.user
    ts["is_owner"] = u["user_id"] == ts["applicant_id"]
    ts["is_ngo"] = u["role"] == "ngo" and u["institution_id"] == ts["institution_id"]
    ts["is_cip"] = u["role"] == "cip"
    if not (ts["is_owner"] or ts["is_ngo"] or u["role"] in ("cip", "registrar", "faculty")):
        abort(403)
    ts["can_edit"] = ((ts["is_owner"] and ts["status"] == "Draft")
                      or (ts["is_ngo"] and ts["status"] in ("Draft", "Submitted")))
    return ts


@bp.route("/<int:timesheet_id>")
@login_required()
def view(timesheet_id):
    ts = _load(timesheet_id)
    entries = db.all(f"""SELECT date, start_time, end_time,
                                EXTRACT(EPOCH FROM (end_time - start_time)) / 3600 AS hours
                         FROM timesheet_entry WHERE timesheet_id = %s ORDER BY date""",
                     (timesheet_id,))
    return render_template("timesheet.html", ts=ts, entries=entries)


@bp.route("/<int:timesheet_id>/entries", methods=["POST"])
@login_required()
def entries(timesheet_id):
    ts = _load(timesheet_id)
    if not ts["can_edit"]:
        abort(403)
    if request.form.get("action") == "delete":
        db.run("DELETE FROM timesheet_entry WHERE timesheet_id = %s AND date = %s",
               (timesheet_id, request.form.get("date")))
        flash("Day removed.", "info")
    else:
        day, start, end = (request.form.get(k) for k in ("date", "start_time", "end_time"))
        try:
            if datetime.strptime(day, "%Y-%m-%d").date() > datetime.now().date():
                flash("You can't record a day in the future.", "bad")
                return redirect(url_for("timesheets.view", timesheet_id=timesheet_id))
            db.run("""INSERT INTO timesheet_entry (date, timesheet_id, start_time, end_time)
                      VALUES (%s, %s, %s, %s)""", (day, timesheet_id, start, end))
            flash("Day added to the timesheet.", "good")
        except psycopg.errors.UniqueViolation:
            db.rollback()
            flash("This day is already on the timesheet. Remove it first to change it.", "bad")
            return redirect(url_for("timesheets.view", timesheet_id=timesheet_id))
        except psycopg.errors.CheckViolation:
            db.rollback()
            flash("The end time must be after the start time.", "bad")
            return redirect(url_for("timesheets.view", timesheet_id=timesheet_id))
        except (ValueError, TypeError, psycopg.errors.DataError,
                psycopg.errors.InvalidDatetimeFormat):
            db.rollback()
            flash("Please give a valid date, start time and end time.", "bad")
            return redirect(url_for("timesheets.view", timesheet_id=timesheet_id))
    db.recompute_timesheet_hours(timesheet_id)
    db.commit()
    return redirect(url_for("timesheets.view", timesheet_id=timesheet_id))


def _set_status(ts, new_status, extra_sql="", params=()):
    db.run(f"UPDATE timesheet SET status = %s {extra_sql} WHERE timesheet_id = %s",
           (new_status, *params, ts["timesheet_id"]))
    action = {"Submitted": "SUBMIT", "Signed": "SIGN", "Approved": "APPROVE"}.get(new_status, "UPDATE")
    db.audit(g.user["user_id"], action, "timesheet", f"status={ts['status']}", f"status={new_status}")


@bp.route("/<int:timesheet_id>/status", methods=["POST"])
@login_required()
def status(timesheet_id):
    ts = _load(timesheet_id)
    action = request.form.get("action")
    student = f"{ts['fname']} {ts['lname']}"
    count = db.value("SELECT COUNT(*) FROM timesheet_entry WHERE timesheet_id = %s", (timesheet_id,))

    if action == "submit" and ts["is_owner"] and ts["status"] == "Draft":
        if not count:
            flash("Add at least one day before submitting.", "bad")
            return redirect(url_for("timesheets.view", timesheet_id=timesheet_id))
        _set_status(ts, "Submitted")
        db.notify_many(db.staff_of_institution(ts["institution_id"]),
                       f"Timesheet submitted by {student} is waiting for your signature.")
        flash("Timesheet submitted. The NGO will check and sign it.", "good")

    elif action == "sign" and ts["is_ngo"] and ts["status"] == "Submitted":
        _set_status(ts, "Signed", ", signed_by = %s, signed_at = NOW()", (g.user["user_id"],))
        db.notify(ts["applicant_id"], f"{ts['institution']} signed your timesheet "
                                      f"({float(ts['total_hours']):g} h). It is now with the CIP office.")
        db.notify_many(db.aui_staff_of_department(1),
                       f"Timesheet of {student} signed by {ts['institution']} - ready for approval.")
        flash("Timesheet signed and sent to the CIP office.", "good")

    elif action == "return" and ts["is_ngo"] and ts["status"] == "Submitted":
        _set_status(ts, "Draft")
        db.notify(ts["applicant_id"], f"{ts['institution']} sent your timesheet back for corrections.")
        flash("Timesheet sent back to the student.", "info")

    elif action == "approve" and ts["is_cip"] and ts["status"] == "Signed":
        _set_status(ts, "Approved", ", approved_at = NOW()")
        db.run("""UPDATE application SET status = 'Completed'
                  WHERE application_id = %s AND status = 'Accepted'""", (ts["application_id"],))
        db.notify(ts["applicant_id"], f"The CIP office approved your timesheet "
                                      f"({float(ts['total_hours']):g} h at {ts['institution']}).")
        flash("Timesheet approved.", "good")

    elif action == "reject" and ts["is_cip"] and ts["status"] == "Signed":
        _set_status(ts, "Submitted", ", signed_by = NULL, signed_at = NULL")
        db.notify_many(db.staff_of_institution(ts["institution_id"]),
                       f"The CIP office sent back the timesheet of {student}. Please check it again.")
        flash("Timesheet sent back to the NGO.", "info")
    else:
        abort(403)
    db.commit()
    return redirect(url_for("timesheets.view", timesheet_id=timesheet_id))
