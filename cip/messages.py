"""Messages (conversations) and notifications, for every user."""
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from . import db
from .auth import load_all_users, login_required

bp = Blueprint("messages", __name__)


def _me():
    return g.user["user_id"]


@bp.route("/messages")
@login_required()
def inbox():
    convs = db.all("""
        SELECT c.conv_id, c.conv_type, c.conv_created_at,
               (SELECT STRING_AGG(u.fname || ' ' || u.lname, ', ' ORDER BY u.lname)
                  FROM conv_participation p JOIN "user" u ON u.user_id = p.user_id
                 WHERE p.conv_id = c.conv_id AND p.user_id <> %(me)s) AS others,
               last.msg_body AS last_body, last.msg_sent_at AS last_at,
               (SELECT COUNT(*) FROM message m WHERE m.conv_id = c.conv_id AND m.user_id <> %(me)s
                   AND m.msg_read_at IS NULL) AS unread
        FROM conversation c
        JOIN conv_participation me ON me.conv_id = c.conv_id AND me.user_id = %(me)s
        LEFT JOIN LATERAL (SELECT msg_body, msg_sent_at FROM message m WHERE m.conv_id = c.conv_id
                           ORDER BY msg_sent_at DESC LIMIT 1) last ON TRUE
        ORDER BY COALESCE(last.msg_sent_at, c.conv_created_at) DESC""", {"me": _me()})
    return render_template("messages/inbox.html", convs=convs)


@bp.route("/messages/<int:conv_id>", methods=["GET", "POST"])
@login_required()
def conversation(conv_id):
    if not db.value("SELECT COUNT(*) FROM conv_participation WHERE conv_id = %s AND user_id = %s",
                    (conv_id, _me())):
        abort(404)
    if request.method == "POST":
        body = request.form.get("msg_body", "").strip()
        if body:
            db.run("INSERT INTO message (msg_body, conv_id, user_id) VALUES (%s, %s, %s)", (body, conv_id, _me()))
            db.commit()
        return redirect(url_for("messages.conversation", conv_id=conv_id))
    db.run("""UPDATE message SET msg_read_at = NOW()
              WHERE conv_id = %s AND user_id <> %s AND msg_read_at IS NULL""", (conv_id, _me()))
    db.commit()
    msgs = db.all("""SELECT m.*, u.fname, u.lname FROM message m JOIN "user" u ON u.user_id = m.user_id
                     WHERE m.conv_id = %s ORDER BY m.msg_sent_at, m.msg_id""", (conv_id,))
    people = db.all("""SELECT u.user_id, u.fname, u.lname FROM conv_participation p
                       JOIN "user" u ON u.user_id = p.user_id WHERE p.conv_id = %s ORDER BY u.lname""", (conv_id,))
    conv = db.one("SELECT * FROM conversation WHERE conv_id = %s", (conv_id,))
    return render_template("messages/conversation.html", conv=conv, msgs=msgs, people=people)


@bp.route("/messages/new", methods=["GET", "POST"])
@login_required()
def new():
    if request.method == "POST":
        to = request.form.get("to", type=int)
        body = request.form.get("msg_body", "").strip()
        if not to or to == _me() or not body or not db.value('SELECT COUNT(*) FROM "user" WHERE user_id = %s', (to,)):
            flash("Choose a recipient and write a message.", "bad")
            return redirect(url_for("messages.new"))
        conv_id = db.value("""
            SELECT c.conv_id FROM conversation c
            WHERE c.conv_type = 'Direct'
              AND EXISTS (SELECT 1 FROM conv_participation p WHERE p.conv_id = c.conv_id AND p.user_id = %s)
              AND EXISTS (SELECT 1 FROM conv_participation p WHERE p.conv_id = c.conv_id AND p.user_id = %s)
              AND (SELECT COUNT(*) FROM conv_participation p WHERE p.conv_id = c.conv_id) = 2
            LIMIT 1""", (_me(), to))
        if not conv_id:
            conv_id = db.next_id("conversation")
            db.run("INSERT INTO conversation (conv_id, conv_type) VALUES (%s, 'Direct')", (conv_id,))
            db.run("INSERT INTO conv_participation (user_id, conv_id) VALUES (%s, %s), (%s, %s)",
                   (_me(), conv_id, to, conv_id))
        db.run("INSERT INTO message (msg_body, conv_id, user_id) VALUES (%s, %s, %s)", (body, conv_id, _me()))
        db.notify(to, f"New message from {g.user['fname']} {g.user['lname']}.")
        db.commit()
        return redirect(url_for("messages.conversation", conv_id=conv_id))
    users = [u for u in load_all_users() if u["user_id"] != _me()]
    return render_template("messages/new.html", users=users, selected=request.args.get("to", type=int))


@bp.route("/notifications", methods=["GET", "POST"])
@login_required()
def notifications():
    if request.method == "POST":
        db.run("UPDATE notification SET notif_is_read = TRUE WHERE user_id = %s AND NOT notif_is_read", (_me(),))
        db.commit()
        return redirect(url_for("messages.notifications"))
    rows = db.all("""SELECT * FROM notification WHERE user_id = %s
                     ORDER BY notif_created_at DESC, notif_id DESC LIMIT 100""", (_me(),))
    return render_template("messages/notifications.html", rows=rows)
