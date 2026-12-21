"""Clearloom advertiser API (app).

Advertiser-facing clean-room API: registration/login, campaigns, encrypted conversion
report submission, differentially-private summary jobs, and an operator attestation
batch-import feature. Serves the advertiser SPA. Talks to the internal coordinator for
aggregation; holds no attestation secret and never sees the flag.
"""
from __future__ import annotations

import json
import os
import secrets
import sqlite3
import time
import unicodedata
import uuid
from functools import wraps

import requests
from flask import Flask, Response, g, jsonify, request, send_from_directory
from werkzeug.security import check_password_hash, generate_password_hash

from validate import fetch_registry, validate_registry_url

DATA_DIR = os.environ.get("CL_DATA_DIR", "/data")
APP_DB = os.path.join(DATA_DIR, "app.db")
COORD_URL = os.environ.get("CL_COORD_URL", "http://coord:8002")
STATIC_DIR = os.environ.get("CL_STATIC_DIR", os.path.join(os.path.dirname(__file__), "static"))
SESSION_COOKIE = "cl_session"
SESSION_TTL = 12 * 3600

app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 512 * 1024


# --------------------------------------------------------------------------
# DB
# --------------------------------------------------------------------------
def db():
    if "db" not in g:
        conn = sqlite3.connect(APP_DB, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=5000")
        conn.execute("PRAGMA foreign_keys=ON")
        g.db = conn
    return g.db


@app.teardown_appcontext
def _close_db(exc):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_db():
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(APP_DB)
    conn.executescript(
        """
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS advertisers(
            id TEXT PRIMARY KEY, username TEXT UNIQUE, display_name TEXT, pw_hash TEXT,
            role TEXT CHECK(role IN('advertiser','operator','system')) DEFAULT 'advertiser',
            api_key TEXT, created_at TEXT);
        CREATE TABLE IF NOT EXISTS campaigns(
            id TEXT PRIMARY KEY, owner_id TEXT, name TEXT, bucket_domain INTEGER,
            epsilon REAL DEFAULT 1.0, created_at TEXT,
            FOREIGN KEY(owner_id) REFERENCES advertisers(id));
        CREATE TABLE IF NOT EXISTS report_batches(
            id TEXT PRIMARY KEY, campaign_id TEXT, owner_id TEXT,
            source TEXT CHECK(source IN('inline','import')), status TEXT,
            report_count INTEGER, created_at TEXT,
            FOREIGN KEY(campaign_id) REFERENCES campaigns(id));
        CREATE TABLE IF NOT EXISTS reports(
            id TEXT PRIMARY KEY, batch_id TEXT, ct_id TEXT, created_at TEXT,
            FOREIGN KEY(batch_id) REFERENCES report_batches(id));
        CREATE TABLE IF NOT EXISTS jobs(
            id TEXT PRIMARY KEY, campaign_id TEXT, owner_id TEXT, spec_json TEXT,
            mode TEXT, status TEXT, result_ref TEXT, created_at TEXT);
        CREATE TABLE IF NOT EXISTS sessions(
            token TEXT PRIMARY KEY, advertiser_id TEXT, created_at TEXT, expires_at TEXT);
        CREATE TABLE IF NOT EXISTS import_jobs(
            id TEXT PRIMARY KEY, owner_id TEXT, source_url TEXT, payload_json TEXT,
            status TEXT, result_ref TEXT, created_at TEXT);
        """
    )
    conn.commit()
    conn.close()


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def norm_username(u: str) -> str:
    return unicodedata.normalize("NFKC", (u or "")).strip().lower()


def err(msg: str, code: int = 400):
    return jsonify({"error": msg}), code


# --- simple in-memory rate limiting (per key); prod would use a shared store ---
_rl: dict[str, list[float]] = {}


def rate_limit(key: str, limit: int, window: float = 60.0) -> bool:
    nowt = time.time()
    bucket = [t for t in _rl.get(key, []) if nowt - t < window]
    if len(bucket) >= limit:
        _rl[key] = bucket
        return False
    bucket.append(nowt)
    _rl[key] = bucket
    return True


def client_ip() -> str:
    return request.headers.get("X-Forwarded-For", request.remote_addr or "?").split(",")[0].strip()


def current_user():
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    row = db().execute(
        "SELECT a.* FROM sessions s JOIN advertisers a ON a.id=s.advertiser_id "
        "WHERE s.token=? AND s.expires_at > ?", (token, now())
    ).fetchone()
    return row


def require_session(fn):
    @wraps(fn)
    def inner(*a, **kw):
        user = current_user()
        if user is None:
            return err("authentication_required", 401)
        g.user = user
        return fn(*a, **kw)
    return inner


# --------------------------------------------------------------------------
# Error handlers
# --------------------------------------------------------------------------
@app.errorhandler(404)
def _404(e):
    if request.path.startswith("/api/"):
        return err("not_found", 404)
    return _serve_spa()


@app.errorhandler(413)
def _413(e):
    return err("payload_too_large", 413)


@app.errorhandler(Exception)
def _500(e):
    return err("internal_error", 500)


# --------------------------------------------------------------------------
# Auth
# --------------------------------------------------------------------------
@app.get("/healthz")
def healthz():
    return jsonify({"status": "ok"})


@app.post("/api/v2/register")
def register():
    if not rate_limit("reg:" + client_ip(), 10):
        return err("rate_limited", 429)
    body = request.get_json(silent=True) or {}
    username = norm_username(body.get("username", ""))
    password = body.get("password", "")
    display = (body.get("display_name") or username)[:64]
    if len(username) < 3 or len(username) > 40:
        return err("invalid_username")
    if len(password) < 8:
        return err("password_too_short")
    if db().execute("SELECT 1 FROM advertisers WHERE username=?", (username,)).fetchone():
        return err("username_taken", 409)
    uid = str(uuid.uuid4())
    db().execute(
        "INSERT INTO advertisers(id,username,display_name,pw_hash,role,api_key,created_at) "
        "VALUES(?,?,?,?,?,?,?)",
        (uid, username, display, generate_password_hash(password), "advertiser",
         "clk_" + secrets.token_hex(16), now()),
    )
    db().commit()
    return jsonify({"id": uid, "username": username, "display_name": display})


def _issue_session(uid: str) -> Response:
    token = secrets.token_urlsafe(32)
    exp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + SESSION_TTL))
    db().execute("INSERT INTO sessions(token,advertiser_id,created_at,expires_at) VALUES(?,?,?,?)",
                 (token, uid, now(), exp))
    db().commit()
    resp = jsonify({"status": "ok"})
    resp.set_cookie(SESSION_COOKIE, token, httponly=True, samesite="Lax", max_age=SESSION_TTL)
    return resp


@app.post("/api/v2/login")
def login():
    if not rate_limit("login:" + client_ip(), 15):
        return err("rate_limited", 429)
    body = request.get_json(silent=True) or {}
    username = norm_username(body.get("username", ""))
    password = body.get("password", "")
    row = db().execute("SELECT * FROM advertisers WHERE username=?", (username,)).fetchone()
    if row is None or not check_password_hash(row["pw_hash"], password):
        return err("invalid_credentials", 401)
    return _issue_session(row["id"])


@app.post("/api/v2/logout")
def logout():
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        db().execute("DELETE FROM sessions WHERE token=?", (token,))
        db().commit()
    resp = jsonify({"status": "ok"})
    resp.delete_cookie(SESSION_COOKIE)
    return resp


@app.get("/api/v2/me")
@require_session
def me():
    u = g.user
    return jsonify({"id": u["id"], "username": u["username"],
                    "display_name": u["display_name"], "role": u["role"]})


# --------------------------------------------------------------------------
# Campaigns / reports / jobs
# --------------------------------------------------------------------------
@app.get("/api/v2/campaigns")
@require_session
def list_campaigns():
    rows = db().execute(
        "SELECT * FROM campaigns WHERE owner_id=? ORDER BY created_at DESC", (g.user["id"],)
    ).fetchall()
    return jsonify({"campaigns": [dict(r) for r in rows]})


@app.post("/api/v2/campaigns")
@require_session
def create_campaign():
    body = request.get_json(silent=True) or {}
    name = (body.get("name") or "").strip()[:80]
    if not name:
        return err("name_required")
    cid = str(uuid.uuid4())
    db().execute(
        "INSERT INTO campaigns(id,owner_id,name,bucket_domain,epsilon,created_at) "
        "VALUES(?,?,?,?,?,?)",
        (cid, g.user["id"], name, int(body.get("bucket_domain", 256)),
         float(body.get("epsilon", 1.0)), now()),
    )
    db().commit()
    return jsonify({"id": cid, "name": name})


def _own_campaign(cid: str):
    return db().execute("SELECT * FROM campaigns WHERE id=? AND owner_id=?",
                        (cid, g.user["id"])).fetchone()


@app.post("/api/v2/campaigns/<cid>/reports")
@require_session
def submit_reports(cid):
    if not rate_limit("submit:" + g.user["id"], 60):
        return err("rate_limited", 429)
    if _own_campaign(cid) is None:
        return err("not_found", 404)
    body = request.get_json(silent=True) or {}
    reports = body.get("reports") or []
    if not isinstance(reports, list) or not reports:
        return err("reports_required")
    reports = reports[:1000]
    batch_id = str(uuid.uuid4())
    db().execute(
        "INSERT INTO report_batches(id,campaign_id,owner_id,source,status,report_count,created_at) "
        "VALUES(?,?,?,?,?,?,?)",
        (batch_id, cid, g.user["id"], "inline", "sealed", len(reports), now()),
    )
    for r in reports:
        db().execute("INSERT INTO reports(id,batch_id,ct_id,created_at) VALUES(?,?,?,?)",
                     (str(uuid.uuid4()), batch_id, str(r.get("ct_id", secrets.token_hex(8)))[:64],
                      now()))
    db().commit()
    return jsonify({"batch_id": batch_id, "report_count": len(reports)})


@app.get("/api/v2/campaigns/<cid>/batches")
@require_session
def list_batches(cid):
    if _own_campaign(cid) is None:
        return err("not_found", 404)
    rows = db().execute("SELECT * FROM report_batches WHERE campaign_id=? ORDER BY created_at DESC",
                        (cid,)).fetchall()
    return jsonify({"batches": [dict(r) for r in rows]})


@app.post("/api/v2/campaigns/<cid>/jobs")
@require_session
def create_job(cid):
    camp = _own_campaign(cid)
    if camp is None:
        return err("not_found", 404)
    body = request.get_json(silent=True) or {}
    mode = body.get("mode", "noised_summary")
    if mode not in ("noised_summary", "dp_histogram"):
        return err("unsupported_mode")
    total = db().execute(
        "SELECT COALESCE(SUM(report_count),0) n FROM report_batches WHERE campaign_id=?", (cid,)
    ).fetchone()["n"]
    # Forward to the internal coordinator for aggregation + DP noise.
    try:
        resp = requests.post(f"{COORD_URL}/aggregate", json={
            "campaign_ref": cid, "mode": mode, "epsilon": camp["epsilon"],
            "report_count": int(total), "buckets": int(body.get("buckets", 8)),
        }, timeout=10)
        result = resp.json()
    except Exception:
        return err("coordinator_unavailable", 502)
    job_id = str(uuid.uuid4())
    db().execute(
        "INSERT INTO jobs(id,campaign_id,owner_id,spec_json,mode,status,result_ref,created_at) "
        "VALUES(?,?,?,?,?,?,?,?)",
        (job_id, cid, g.user["id"], json.dumps(body)[:2048], mode, "done",
         json.dumps(result)[:4096], now()),
    )
    db().commit()
    return jsonify({"job_id": job_id, "mode": mode, "result": result})


@app.get("/api/v2/campaigns/<cid>/jobs")
@require_session
def list_jobs(cid):
    if _own_campaign(cid) is None:
        return err("not_found", 404)
    rows = db().execute("SELECT * FROM jobs WHERE campaign_id=? ORDER BY created_at DESC",
                        (cid,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        try:
            d["result"] = json.loads(d.pop("result_ref") or "null")
        except ValueError:
            d["result"] = None
        out.append(d)
    return jsonify({"jobs": out})


# --------------------------------------------------------------------------
# Operator attestation batch-import feature
#   Authorization for the operator area is enforced at the edge (path-scoped rule
#   guarding the operator routes); this handler requires an authenticated session.
# --------------------------------------------------------------------------
@app.post("/api/v2/operator/attestations/import")
@require_session
def operator_import():
    if not rate_limit("import:" + g.user["id"], 30):
        return err("rate_limited", 429)
    body = request.get_json(silent=True) or {}
    url = body.get("url", "")
    payload = body.get("payload")
    if not isinstance(url, str) or not url:
        return err("url_required")

    ok, info = validate_registry_url(url)
    import_id = str(uuid.uuid4())
    db().execute(
        "INSERT INTO import_jobs(id,owner_id,source_url,payload_json,status,result_ref,created_at) "
        "VALUES(?,?,?,?,?,?,?)",
        (import_id, g.user["id"], url[:512], json.dumps(payload)[:8192] if payload else None,
         "pending", None, now()),
    )
    db().commit()
    if not ok:
        db().execute("UPDATE import_jobs SET status=? WHERE id=?", ("rejected", import_id))
        db().commit()
        return err(info)

    try:
        result = fetch_registry(url, payload)
    except Exception:
        db().execute("UPDATE import_jobs SET status=? WHERE id=?", ("fetch_failed", import_id))
        db().commit()
        return err("registry_fetch_failed", 502)

    db().execute("UPDATE import_jobs SET status=?, result_ref=? WHERE id=?",
                 ("done", json.dumps(result)[:8192], import_id))
    db().commit()
    return jsonify({"import_id": import_id, **result})


# --------------------------------------------------------------------------
# Static SPA
# --------------------------------------------------------------------------
def _serve_spa():
    index = os.path.join(STATIC_DIR, "index.html")
    if os.path.exists(index):
        return send_from_directory(STATIC_DIR, "index.html")
    return Response("Clearloom", mimetype="text/plain")


@app.get("/")
def root():
    return _serve_spa()


@app.get("/<path:path>")
def static_or_spa(path):
    full = os.path.join(STATIC_DIR, path)
    if os.path.isfile(full):
        return send_from_directory(STATIC_DIR, path)
    return _serve_spa()


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=8001)
