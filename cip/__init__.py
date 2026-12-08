"""CIP App - Civic Involvement Program, Al Akhawayn University.

Flask application factory. Run locally with `python run.py`; on Vercel the app is
served by api/index.py.
"""
import os
import secrets
from datetime import date, datetime, time
from decimal import Decimal

from flask import Flask, abort, g, render_template, request, session, url_for

from . import db


def create_app():
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY") or "dev-only-change-me"
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["SESSION_COOKIE_SECURE"] = bool(os.environ.get("VERCEL"))
    # Minimum fieldwork hours before the CIP office can ask the Registrar for course access.
    app.config["MIN_HOURS"] = float(os.environ.get("CIP_MIN_HOURS", "60"))

    from . import auth, public, student, ngo, cip, registrar, messages, reports, timesheets
    for module in (auth, public, student, ngo, cip, registrar, messages, reports, timesheets):
        app.register_blueprint(module.bp)

    app.teardown_appcontext(db.close)

    @app.before_request
    def _before():
        if request.method == "POST":
            token = session.get("_csrf")
            if not token or token != request.form.get("_csrf"):
                abort(400, "Your form expired. Please go back, reload the page and try again.")
        auth.before_request()

    @app.context_processor
    def _globals():
        def csrf_token():
            if "_csrf" not in session:
                session["_csrf"] = secrets.token_urlsafe(24)
            return session["_csrf"]

        unread = 0
        if g.get("user"):
            unread = db.value(
                "SELECT COUNT(*) FROM notification WHERE user_id = %s AND NOT notif_is_read",
                (g.user["user_id"],))
        my_home = url_for(auth.home_endpoint(g.user)) if g.get("user") else None
        return {"csrf_token": csrf_token, "user": g.get("user"), "unread_count": unread, "my_home": my_home,
                "MIN_HOURS": app.config["MIN_HOURS"], "today": date.today()}

    # ---------- template filters ----------
    @app.template_filter("d")
    def fmt_date(v):
        if v is None:
            return "-"
        if isinstance(v, (date, datetime)):
            return v.strftime("%d %b %Y")
        return str(v)

    @app.template_filter("dt")
    def fmt_datetime(v):
        if v is None:
            return "-"
        if isinstance(v, datetime):
            return v.strftime("%d %b %Y, %H:%M")
        return fmt_date(v)

    @app.template_filter("t")
    def fmt_time(v):
        if v is None:
            return "-"
        if isinstance(v, time):
            return v.strftime("%H:%M")
        return str(v)

    @app.template_filter("h")
    def fmt_hours(v):
        if v is None:
            return "0"
        v = float(v)
        return f"{v:.0f}" if v == int(v) else f"{v:.1f}"

    @app.template_filter("cell")
    def fmt_cell(v):
        if v is None:
            return "NULL"
        if isinstance(v, Decimal):
            return f"{v:.2f}"
        if isinstance(v, bool):
            return "Yes" if v else "No"
        if isinstance(v, datetime):
            return v.strftime("%Y-%m-%d %H:%M")
        return str(v)

    @app.template_filter("status")
    def status_class(v):
        v = (v or "").lower()
        if v in {"approved", "verified", "accepted", "completed", "validated", "granted",
                 "resolved", "signed", "excellent", "very good", "low"}:
            return "good"
        if v in {"pending", "submitted", "in progress", "scheduled", "open", "medium", "good"}:
            return "warn"
        if v in {"rejected", "withdrawn", "denied", "high", "cancelled", "expired", "poor"}:
            return "bad"
        if v in {"draft"}:
            return "info"
        return "neutral"

    @app.errorhandler(400)
    @app.errorhandler(403)
    @app.errorhandler(404)
    def _error(e):
        messages = {400: "Bad request", 403: "You don't have access to this page",
                    404: "Page not found"}
        return render_template("error.html", code=e.code, title=messages.get(e.code, "Error"),
                               detail=getattr(e, "description", "")), e.code

    return app
