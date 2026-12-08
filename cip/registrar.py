"""Registrar: give students access to add the CIP course after the CIP office's request."""
from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, url_for

from . import db
from .auth import login_required

bp = Blueprint("registrar", __name__, url_prefix="/registrar")


@bp.route("/", methods=["GET", "POST"])
@login_required("registrar")
def dashboard():
    if request.method == "POST":
        gid = request.form.get("grant_id", type=int)
        status = "Granted" if request.form.get("decision") == "grant" else "Denied"
        grant = db.one("""SELECT g.*, u.fname, u.lname FROM course_access_grant g
                          JOIN "user" u ON u.user_id = g.grantee_id
                          WHERE g.grant_id = %s AND g.grant_status = 'Pending'""", (gid,))
        if not grant:
            abort(404)
        db.run("""UPDATE course_access_grant SET grant_status = %s, processed_by = %s,
                  granted_at = CASE WHEN %s::text = 'Granted' THEN NOW() ELSE NULL END
                  WHERE grant_id = %s""", (status, g.user["user_id"], status, gid))
        if status == "Granted":
            db.notify(grant["grantee_id"], "Your course access request has been granted by the Registrar's "
                                           "Office. You can now add the CIP course on the AUI website.")
        else:
            db.notify(grant["grantee_id"], "The Registrar's Office could not grant your CIP course access. "
                                           "Please contact the Registrar (prerequisite FYE 2 required).")
        db.notify(grant["requested_by"], f"Registrar decision for {grant['fname']} {grant['lname']}: {status}.")
        db.audit(g.user["user_id"], "PROCESS", "course_access_grant", "grant_status=Pending",
                 f"grant_status={status}")
        db.commit()
        flash(f"Request {status.lower()}.", "good")
        return redirect(url_for("registrar.dashboard"))

    rows = db.all("""
        SELECT g.*, u.fname, u.lname, u.email, st.university_id, st.major, st.year_status,
               r.fname AS req_fname, r.lname AS req_lname, p.fname AS proc_fname, p.lname AS proc_lname,
               (SELECT COALESCE(SUM(ts.total_hours), 0) FROM application a
                  JOIN timesheet ts ON ts.application_id = a.application_id
                 WHERE a.applicant_id = g.grantee_id AND ts.status = 'Approved') AS approved_hours
        FROM course_access_grant g JOIN "user" u ON u.user_id = g.grantee_id
        JOIN student st ON st.user_id = g.grantee_id
        JOIN "user" r ON r.user_id = g.requested_by LEFT JOIN "user" p ON p.user_id = g.processed_by
        ORDER BY (g.grant_status = 'Pending') DESC, g.requested_at DESC""")
    return render_template("registrar/dashboard.html",
                           pending=[r for r in rows if r["grant_status"] == "Pending"],
                           done=[r for r in rows if r["grant_status"] != "Pending"])
