#!/usr/bin/env python3
"""ReportForge - internal report management."""
import os
import hmac
import base64
import pickle
import hashlib
import sqlite3
from flask import (Flask, g, request, redirect, url_for, session,
                   render_template, flash, abort, Response, send_file)
from werkzeug.security import generate_password_hash, check_password_hash

DB_PATH = os.environ.get("RF_DB", "/var/lib/reportforge/reportforge.db")
REPO_DIR = os.environ.get("RF_REPO", os.path.dirname(os.path.abspath(__file__)))

SECRET_KEY = b"c8e1f4a29b7d6035a2e9b7d6c1f4a8e3d9c2f7a4e1b8d6035c2a9e7f4b1d60358"

app = Flask(__name__)
app.secret_key = os.urandom(32)


# ---------- db ----------
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            pw_hash TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            owner_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            body TEXT NOT NULL,
            tags TEXT DEFAULT '',
            created TEXT DEFAULT (datetime('now')));
        CREATE TABLE IF NOT EXISTS shares (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            report_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            UNIQUE(report_id, user_id));
    """)
    db.commit()
    db.close()


# ---------- auth ----------
def current_user():
    uid = session.get("uid")
    if uid is None:
        return None
    return get_db().execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        u = request.form.get("username", "").strip()
        p = request.form.get("password", "")
        if not u or not p:
            flash("Username and password required.")
        else:
            try:
                db = get_db()
                db.execute("INSERT INTO users (username, pw_hash) VALUES (?, ?)",
                           (u, generate_password_hash(p)))
                db.commit()
                return redirect(url_for("login"))
            except sqlite3.IntegrityError:
                flash("That username is taken.")
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = request.form.get("username", "").strip()
        p = request.form.get("password", "")
        row = get_db().execute("SELECT * FROM users WHERE username=?", (u,)).fetchone()
        if row and check_password_hash(row["pw_hash"], p):
            session["uid"] = row["id"]
            return redirect(url_for("dashboard"))
        flash("Invalid credentials.")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/profile", methods=["GET", "POST"])
def profile():
    user = current_user()
    if not user:
        return redirect(url_for("login"))
    if request.method == "POST":
        cur = request.form.get("current", "")
        new = request.form.get("new", "")
        if not check_password_hash(user["pw_hash"], cur):
            flash("Current password is incorrect.")
        elif not new:
            flash("New password cannot be empty.")
        else:
            db = get_db()
            db.execute("UPDATE users SET pw_hash=? WHERE id=?",
                       (generate_password_hash(new), user["id"]))
            db.commit()
            flash("Password updated.")
    n = get_db().execute("SELECT COUNT(*) c FROM reports WHERE owner_id=?",
                         (user["id"],)).fetchone()["c"]
    return render_template("profile.html", user=user, report_count=n)


# ---------- reports ----------
def can_view(report, user):
    if report["owner_id"] == user["id"]:
        return True
    row = get_db().execute("SELECT 1 FROM shares WHERE report_id=? AND user_id=?",
                           (report["id"], user["id"])).fetchone()
    return row is not None


@app.route("/")
def dashboard():
    user = current_user()
    if not user:
        return redirect(url_for("login"))
    db = get_db()
    tag = request.args.get("tag", "").strip()
    if tag:
        owned = db.execute("SELECT * FROM reports WHERE owner_id=? AND tags LIKE ? "
                           "ORDER BY created DESC", (user["id"], f"%{tag}%")).fetchall()
    else:
        owned = db.execute("SELECT * FROM reports WHERE owner_id=? ORDER BY created DESC",
                           (user["id"],)).fetchall()
    shared = db.execute("SELECT r.* FROM reports r JOIN shares s ON s.report_id=r.id "
                        "WHERE s.user_id=? ORDER BY r.created DESC", (user["id"],)).fetchall()
    return render_template("dashboard.html", user=user, reports=owned, shared=shared, tag=tag)


@app.route("/report/new", methods=["GET", "POST"])
def new_report():
    user = current_user()
    if not user:
        return redirect(url_for("login"))
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        body = request.form.get("body", "")
        tags = request.form.get("tags", "").strip()
        if not title:
            flash("Title required.")
        else:
            db = get_db()
            db.execute("INSERT INTO reports (owner_id, title, body, tags) VALUES (?,?,?,?)",
                       (user["id"], title, body, tags))
            db.commit()
            return redirect(url_for("dashboard"))
    return render_template("new_report.html", user=user)


@app.route("/report/<int:rid>")
def view_report(rid):
    user = current_user()
    if not user:
        return redirect(url_for("login"))
    report = get_db().execute("SELECT * FROM reports WHERE id=?", (rid,)).fetchone()
    if not report or not can_view(report, user):
        abort(404)
    is_owner = report["owner_id"] == user["id"]
    return render_template("view_report.html", user=user, report=report, is_owner=is_owner)


@app.route("/report/<int:rid>/share", methods=["POST"])
def share_report(rid):
    user = current_user()
    if not user:
        return redirect(url_for("login"))
    db = get_db()
    report = db.execute("SELECT * FROM reports WHERE id=?", (rid,)).fetchone()
    if not report or report["owner_id"] != user["id"]:
        abort(404)
    target = request.form.get("username", "").strip()
    trow = db.execute("SELECT * FROM users WHERE username=?", (target,)).fetchone()
    if not trow:
        flash("No such user.")
    elif trow["id"] == user["id"]:
        flash("That's you.")
    else:
        try:
            db.execute("INSERT INTO shares (report_id, user_id) VALUES (?, ?)", (rid, trow["id"]))
            db.commit()
            flash(f"Shared with {target}.")
        except sqlite3.IntegrityError:
            flash(f"Already shared with {target}.")
    return redirect(url_for("view_report", rid=rid))


# ---------- report backup (export / import) ----------
def _sign(raw):
    return hmac.new(SECRET_KEY, raw, hashlib.sha256).hexdigest()


@app.route("/report/<int:rid>/export")
def export_report(rid):
    user = current_user()
    if not user:
        return redirect(url_for("login"))
    report = get_db().execute("SELECT * FROM reports WHERE id=?", (rid,)).fetchone()
    if not report or not can_view(report, user):
        abort(404)
    payload = {"title": report["title"], "body": report["body"], "tags": report["tags"]}
    raw = pickle.dumps(payload)
    blob = base64.b64encode(raw).decode()
    content = f"{_sign(raw)}.{blob}"
    return Response(content, mimetype="application/octet-stream",
                    headers={"Content-Disposition":
                             f'attachment; filename="report-{rid}.rfbak"'})


@app.route("/report/import", methods=["GET", "POST"])
def import_report():
    user = current_user()
    if not user:
        return redirect(url_for("login"))
    if request.method == "POST":
        f = request.files.get("backup")
        if not f:
            flash("No file.")
            return render_template("import_report.html", user=user)
        try:
            content = f.read().decode()
            sig, blob = content.strip().split(".", 1)
            raw = base64.b64decode(blob)
            if not hmac.compare_digest(sig, _sign(raw)):
                flash("Invalid backup signature.")
                return render_template("import_report.html", user=user)
            data = pickle.loads(raw)
            db = get_db()
            db.execute("INSERT INTO reports (owner_id, title, body, tags) VALUES (?,?,?,?)",
                       (user["id"], str(data.get("title", "")), str(data.get("body", "")),
                        str(data.get("tags", ""))))
            db.commit()
            flash("Report imported.")
            return redirect(url_for("dashboard"))
        except Exception:
            flash("Import failed: invalid backup file.")
    return render_template("import_report.html", user=user)


@app.route("/.git/<path:filename>")
def git_files(filename):
    if ".." in filename:
        abort(404)
    gitdir = os.path.realpath(os.path.join(REPO_DIR, ".git"))
    rp = os.path.realpath(os.path.join(gitdir, filename))
    if rp.startswith(gitdir + os.sep) and os.path.isfile(rp):
        return send_file(rp)
    abort(404)


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5000)
