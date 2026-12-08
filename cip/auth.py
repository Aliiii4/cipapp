"""Login, registration and roles.

A user's role comes from the table they appear in:
  student            -> student
  institution_staff  -> ngo (NGO / partner institution staff)
  aui_staff dep 1    -> cip (CIP office)
  aui_staff dep 2    -> registrar
  other aui_staff    -> faculty (professors, deans: read-only follow-up for the round table)
"""
import os
from datetime import date
from functools import wraps

import bcrypt
import psycopg
from flask import (Blueprint, abort, flash, g, redirect, render_template, request,
                   session, url_for)

from . import db

bp = Blueprint("auth", __name__)

CIP_DEP = 1
REGISTRAR_DEP = 2
ROLE_LABELS = {"student": "Student", "ngo": "NGO staff", "cip": "CIP office",
               "registrar": "Registrar", "faculty": "AUI faculty / staff"}
HOME = {"student": "student.dashboard", "ngo": "ngo.dashboard", "cip": "cip.dashboard",
        "registrar": "registrar.dashboard", "faculty": "cip.dashboard"}


def demo_login_enabled():
    return os.environ.get("DEMO_LOGIN", "1") == "1"


USER_SQL = """
    SELECT u.user_id, u.fname, u.lname, u.email,
           s.user_id IS NOT NULL AS is_student, s.university_id, s.major, s.year_status,
           a.dep_id, a.job_title AS aui_title,
           i.institution_id, i.is_supervisor, i.job_title AS inst_title,
           inst.name AS institution_name
    FROM "user" u
    LEFT JOIN student s ON s.user_id = u.user_id
    LEFT JOIN aui_staff a ON a.user_id = u.user_id
    LEFT JOIN institution_staff i ON i.user_id = u.user_id
    LEFT JOIN institution inst ON inst.institution_id = i.institution_id
"""


def load_user(user_id):
    if user_id is None:
        return None
    return _with_role(db.one(USER_SQL + " WHERE u.user_id = %s", (user_id,)))


def load_all_users():
    return [_with_role(u) for u in db.all(USER_SQL + " ORDER BY u.user_id")]


def _with_role(u):
    if not u:
        return None
    if u["is_student"]:
        u["role"] = "student"
    elif u["institution_id"]:
        u["role"] = "ngo"
    elif u["dep_id"] == CIP_DEP:
        u["role"] = "cip"
    elif u["dep_id"] == REGISTRAR_DEP:
        u["role"] = "registrar"
    elif u["dep_id"]:
        u["role"] = "faculty"
    else:
        u["role"] = None
    u["role_label"] = ROLE_LABELS.get(u["role"], "User")
    u["title"] = u["aui_title"] or u["inst_title"] or u["major"]
    return u


def before_request():
    g.user = None
    uid = session.get("user_id")
    if uid:
        g.user = load_user(uid)
        if g.user is None:
            session.clear()


def login_required(*roles):
    """@login_required() for any signed-in user, @login_required('cip', 'faculty') for roles."""
    def deco(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if g.user is None:
                flash("Please sign in first.", "warn")
                return redirect(url_for("auth.login", next=request.path))
            if roles and g.user["role"] not in roles:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return deco


def home_endpoint(user):
    return HOME.get(user["role"], "public.home")


def hash_password(password):
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(12)).decode()


def check_password(password, hashed):
    try:
        return bcrypt.checkpw(password.encode(), hashed.encode())
    except ValueError:
        return False


def _safe_next(target):
    return target if target and target.startswith("/") and not target.startswith("//") else None


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        row = db.one('SELECT user_id, hashed_password FROM "user" WHERE LOWER(email) = %s',
                     (email,))
        if row and check_password(password, row["hashed_password"]):
            session.clear()
            session["user_id"] = row["user_id"]
            db.audit(row["user_id"], "LOGIN", "user")
            db.commit()
            user = load_user(row["user_id"])
            return redirect(_safe_next(request.args.get("next")) or url_for(home_endpoint(user)))
        flash("Wrong email or password.", "bad")

    demo_users = []
    if demo_login_enabled():
        demo_users = load_all_users()
    return render_template("auth/login.html", demo_users=demo_users)


@bp.route("/login/demo", methods=["POST"])
def demo_login():
    if not demo_login_enabled():
        abort(404)
    user = load_user(request.form.get("user_id", type=int))
    if not user:
        abort(404)
    session.clear()
    session["user_id"] = user["user_id"]
    flash(f"Signed in as {user['fname']} {user['lname']} ({user['role_label']}) - demo mode.", "info")
    return redirect(url_for(home_endpoint(user)))


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("public.home"))


@bp.route("/register", methods=["GET", "POST"])
def register():
    """Students create their own account. NGO staff accounts are created by the CIP office."""
    form = request.form
    if request.method == "POST":
        fields = ["fname", "lname", "email", "password", "date_of_birth",
                  "university_id", "major", "year_status"]
        missing = [f for f in fields if not form.get(f, "").strip()]
        if missing:
            flash("Please fill in every field.", "bad")
        elif len(form["password"]) < 8:
            flash("The password needs at least 8 characters.", "bad")
        elif form["password"] != form.get("password2"):
            flash("The two passwords are different.", "bad")
        else:
            try:
                uid = db.next_id('"user"')
                db.run("""INSERT INTO "user" (user_id, fname, lname, email, hashed_password, date_of_birth)
                          VALUES (%s, %s, %s, %s, %s, %s)""",
                       (uid, form["fname"].strip(), form["lname"].strip(),
                        form["email"].strip().lower(), hash_password(form["password"]),
                        form["date_of_birth"]))
                db.run("""INSERT INTO student (user_id, university_id, major, year_status)
                          VALUES (%s, %s, %s, %s)""",
                       (uid, form["university_id"].strip(), form["major"].strip(),
                        form["year_status"]))
                db.audit(uid, "CREATE", "user", None, f"role=student; email={form['email'].strip().lower()}")
                db.commit()
                session.clear()
                session["user_id"] = uid
                flash("Welcome! Your student account is ready. Start by browsing certified NGOs.", "good")
                return redirect(url_for("student.dashboard"))
            except psycopg.errors.UniqueViolation:
                db.rollback()
                flash("An account with this email or university ID already exists.", "bad")
    return render_template("auth/register.html", form=form, today=date.today())
