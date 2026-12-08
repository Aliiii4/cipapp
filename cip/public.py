"""Public pages: home (the CIP process) and the directory of CIP-certified NGOs."""
from flask import Blueprint, abort, render_template, request

from . import db, queries

bp = Blueprint("public", __name__)


@bp.route("/")
def home():
    stats = db.one("""
        SELECT (SELECT COUNT(*) FROM institution WHERE verification_status = 'Verified') AS ngos,
               (SELECT COUNT(*) FROM certification
                 WHERE certif_status = 'Approved' AND valid_until >= CURRENT_DATE) AS opportunities,
               (SELECT COUNT(*) FROM student) AS students,
               (SELECT COUNT(*) FROM course_access_grant WHERE grant_status = 'Granted') AS granted""")
    return render_template("public/home.html", stats=stats)


@bp.route("/ngos")
def ngos():
    q = request.args.get("q", "").strip()
    cat = request.args.get("category", type=int)
    rows = db.all("""
        SELECT i.institution_id, i.name, i.description, i.address, i.accepts_volunteers,
               c.category_name, cp.contact_name, cp.contact_title, cp.contact_phone, cp.contact_email,
               (SELECT COUNT(*) FROM certification ce
                 WHERE ce.institution_id = i.institution_id AND ce.certif_status = 'Approved'
                   AND ce.valid_until >= CURRENT_DATE) AS certified_opps
        FROM institution i
        JOIN category c ON c.category_id = i.category_id
        JOIN contact_person cp ON cp.contact_id = i.contact_id
        WHERE i.verification_status = 'Verified'
          AND (%(cat)s::int IS NULL OR i.category_id = %(cat)s::int)
          AND (%(q)s::text = '' OR i.name ILIKE %(like)s OR i.description ILIKE %(like)s
               OR i.address ILIKE %(like)s)
        ORDER BY certified_opps DESC, i.name""", {"cat": cat, "q": q, "like": f"%{q}%"})
    return render_template("public/ngos.html", ngos=rows, q=q, cat=cat,
                           categories=queries.categories())


@bp.route("/ngos/<int:institution_id>")
def ngo_detail(institution_id):
    ngo = db.one("""
        SELECT i.*, c.category_name, cp.contact_name, cp.contact_title, cp.contact_phone,
               cp.contact_email, v.fname AS verifier_fname, v.lname AS verifier_lname
        FROM institution i
        JOIN category c ON c.category_id = i.category_id
        JOIN contact_person cp ON cp.contact_id = i.contact_id
        LEFT JOIN "user" v ON v.user_id = i.verified_by
        WHERE i.institution_id = %s""", (institution_id,))
    if not ngo:
        abort(404)
    opps = queries.opportunities("o.institution_id = %s", (institution_id,), order="o.opp_num")
    tasks = db.all("""
        SELECT t.task_title, t.task_type, t.task_estimated_hours, o.title AS opportunity
        FROM task t JOIN opportunity o ON o.institution_id = t.institution_id AND o.opp_num = t.opp_num
        WHERE t.institution_id = %s ORDER BY t.task_id DESC LIMIT 12""", (institution_id,))
    return render_template("public/ngo_detail.html", ngo=ngo, opps=opps, tasks=tasks)
