"""Campus Events: Flask + SQLite backend and static front end."""
import csv
import hashlib
import hmac
import io
import json
import logging
import os
import re
import secrets
import sqlite3
import time
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path

from flask import (Flask, Response, current_app, g, jsonify, render_template,
                   request, send_from_directory, session)

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:  # python-dotenv is optional at runtime
    pass

BASE = Path(__file__).resolve().parent
LETTER = r"[^\W\d_]"
NAME_RE = re.compile(rf"^{LETTER}(?:{LETTER}|[ .'’-]){{1,59}}$")
DEPT_RE = re.compile(rf"^{LETTER}(?:{LETTER}|[ &.,'’()-]){{1,39}}$")
SID_RE = re.compile(r"^RB[0-9]{4}-[0-9]{3}$")
YEARS = {"1st year", "2nd year", "3rd year", "4th year"}
LOGIN_WINDOW, LOGIN_MAX = 300, 5
log = logging.getLogger("campus_events")


def utcnow():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def create_app(config=None):
    app = Flask(__name__, static_folder="static", static_url_path="/static")
    app.config.update(
        DATABASE=os.environ.get("DATABASE_PATH", str(BASE / "instance" / "events.db")),
        SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
        ADMIN_PASSWORD=os.environ.get("ADMIN_PASSWORD", "admin123"),
        EMAIL_DOMAIN=os.environ.get("EMAIL_DOMAIN", "riverbend.edu"),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE") == "1",
        MAX_CONTENT_LENGTH=16 * 1024,
    )
    if config:
        app.config.update(config)
    app.login_attempts = {}
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    @app.teardown_appcontext
    def close_db(_exc):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    register_routes(app)
    with app.app_context():
        init_db()
    return app


# ---------------------------------------------------------------- database
def get_db():
    if "db" not in g:
        path = current_app.config["DATABASE"]
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(path, isolation_level=None, timeout=10)  # autocommit; we use explicit BEGIN
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        g.db = conn
    return g.db


def init_db(reset=False):
    db = get_db()
    if reset:
        db.executescript("DROP TABLE IF EXISTS activity_log; DROP TABLE IF EXISTS registrations; DROP TABLE IF EXISTS events;")
    db.executescript((BASE / "schema.sql").read_text(encoding="utf-8"))
    if db.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 0:
        seed = json.loads((BASE / "seed_events.json").read_text(encoding="utf-8"))
        db.execute("BEGIN")
        for i, e in enumerate(seed["events"], start=1):
            db.execute("INSERT INTO events VALUES (?,?,?,?,?,?,?,?,?,?)",
                       (i, e["category"], e["title"], e["date"], e["time"], e["venue"],
                        e["organizer"], e["description"], e["capacity"], e["base_registered"]))
        for r in seed.get("demo_registrations", []):
            db.execute("INSERT INTO registrations (event_id,name,email,student_id,year,department,token_hash,created_at) VALUES (?,?,?,?,?,?,?,?)",
                       (r["event_id"], r["name"], r["email"], r["student_id"], r["year"], r["department"],
                        hashlib.sha256(secrets.token_bytes(16)).hexdigest(), utcnow()))
        db.execute("COMMIT")


def record(actor, action, detail=""):
    get_db().execute("INSERT INTO activity_log (actor,action,detail,created_at) VALUES (?,?,?,?)",
                     (actor, action, detail[:300], utcnow()))


# ----------------------------------------------------------------- helpers
def hash_token(t):
    return hashlib.sha256(t.encode()).hexdigest()


def csv_cell(v):
    v = "" if v is None else str(v)
    return "'" + v if v[:1] in ("=", "+", "-", "@", "\t", "\r") else v  # spreadsheet formula-injection guard


def csv_response(filename, header, rows):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    for r in rows:
        w.writerow([csv_cell(c) for c in r])
    return Response("\ufeff" + buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"})


def fail(status, message, **extra):
    return jsonify({"error": message, **extra}), status


def validate(data):
    """Return (clean, errors). Field names match the JSON API."""
    domain = current_app.config["EMAIL_DOMAIN"]
    email_re = re.compile(rf"^[a-z0-9._%+-]+@{re.escape(domain)}$")
    errors, clean = {}, {}
    s = lambda k: data.get(k).strip() if isinstance(data.get(k), str) else ""
    name = re.sub(r"\s+", " ", s("name"))
    email, sid, year, dept = s("email").lower(), s("student_id").upper(), s("year"), re.sub(r"\s+", " ", s("department"))
    if not NAME_RE.match(name): errors["name"] = "Enter your full name: letters only, 2 to 60 characters."
    if not email: errors["email"] = "Enter your college email."
    elif not email_re.match(email) or len(email) > 80: errors["email"] = f"Use your college email ending in @{domain}."
    if not SID_RE.match(sid): errors["student_id"] = "Use the format RB2024-117 (RB, year, hyphen, 3 digits)."
    if year not in YEARS: errors["year"] = "Select your year."
    if not DEPT_RE.match(dept): errors["department"] = "Enter your department: letters only, 2 to 40 characters."
    clean.update(name=name, email=email, student_id=sid, year=year, department=dept)
    return clean, errors


def admin_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        if not session.get("admin"):
            return fail(401, "Admin login required.")
        return fn(*a, **kw)
    return wrapper


EVENTS_SQL = """SELECT e.*, e.base_registered + COUNT(r.id) AS registered
                FROM events e LEFT JOIN registrations r ON r.event_id = e.id
                GROUP BY e.id ORDER BY e.id"""


# ------------------------------------------------------------------ routes
def register_routes(app):
    @app.before_request
    def csrf_guard():
        # State-changing admin calls must carry a custom header. Browsers will not send it
        # cross-site without a CORS preflight (which this app never allows), which blocks CSRF.
        if request.path.startswith("/api/admin/") and request.method in ("POST", "PUT", "PATCH", "DELETE"):
            if request.headers.get("X-Requested-With") != "XMLHttpRequest":
                return fail(403, "Missing X-Requested-With header.")

    @app.after_request
    def headers(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "same-origin")
        if request.path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.get("/")
    def index():
        return send_from_directory(app.static_folder, "index.html")

    @app.get("/api/health")
    def health():
        get_db().execute("SELECT 1")
        return jsonify({"status": "ok"})

    @app.get("/api/events")
    def events():
        rows = get_db().execute(EVENTS_SQL).fetchall()
        return jsonify({"events": [dict(r) for r in rows]})

    @app.post("/api/register")
    def register():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return fail(400, "Send a JSON body with Content-Type: application/json.")
        try:
            event_id = int(data.get("event_id"))
        except (TypeError, ValueError):
            return fail(400, "event_id must be a whole number.")
        clean, errors = validate(data)
        if errors:
            return fail(422, "Please fix the highlighted fields.", errors=errors)
        db = get_db()
        token = secrets.token_urlsafe(24)
        db.execute("BEGIN IMMEDIATE")
        try:
            ev = db.execute("SELECT * FROM events WHERE id=?", (event_id,)).fetchone()
            if ev is None:
                db.execute("ROLLBACK")
                return fail(404, "Event not found.")
            taken = db.execute("SELECT COUNT(*) FROM registrations WHERE event_id=?", (event_id,)).fetchone()[0]
            if ev["base_registered"] + taken >= ev["capacity"]:
                db.execute("ROLLBACK")
                return fail(409, "Sorry, this event is sold out.", errors={"email": "Sorry, the last seat was just taken."})
            if db.execute("SELECT 1 FROM registrations WHERE event_id=? AND email=?", (event_id, clean["email"])).fetchone():
                db.execute("ROLLBACK")
                return fail(409, "Already registered.", errors={"email": "This email is already registered for this event."})
            if db.execute("SELECT 1 FROM registrations WHERE event_id=? AND student_id=?", (event_id, clean["student_id"])).fetchone():
                db.execute("ROLLBACK")
                return fail(409, "Already registered.", errors={"student_id": "This student ID is already registered for this event."})
            clash = db.execute("""SELECT e.title FROM registrations r JOIN events e ON e.id=r.event_id
                                  WHERE r.student_id=? AND r.event_id<>? AND e.date=? AND e.time=?""",
                               (clean["student_id"], event_id, ev["date"], ev["time"])).fetchone()
            if clash:
                db.execute("ROLLBACK")
                return fail(409, "Time clash.", errors={"student_id": f"Time clash with “{clash['title']}” at the same date and time."})
            cur = db.execute("""INSERT INTO registrations (event_id,name,email,student_id,year,department,token_hash,created_at)
                                VALUES (?,?,?,?,?,?,?,?)""",
                             (event_id, clean["name"], clean["email"], clean["student_id"], clean["year"],
                              clean["department"], hash_token(token), utcnow()))
            rid = cur.lastrowid
            record(clean["student_id"], "register", f"event {event_id}: {ev['title']}")
            db.execute("COMMIT")
        except sqlite3.IntegrityError:
            db.execute("ROLLBACK")
            return fail(409, "Already registered.", errors={"student_id": "You are already registered for this event."})
        except Exception:
            db.execute("ROLLBACK")
            log.exception("register failed")
            raise
        return jsonify({"registration": {"id": rid, "token": token, "event_id": event_id, **clean}}), 201

    @app.delete("/api/registrations/<int:rid>")
    def cancel(rid):
        token = request.headers.get("X-Cancel-Token", "")
        db = get_db()
        row = db.execute("SELECT * FROM registrations WHERE id=?", (rid,)).fetchone()
        if row is None or not hmac.compare_digest(row["token_hash"], hash_token(token)):
            return fail(404, "Registration not found.")  # same answer for wrong token: no information leak
        db.execute("BEGIN")
        db.execute("DELETE FROM registrations WHERE id=?", (rid,))
        record(row["student_id"], "cancel", f"event {row['event_id']}")
        db.execute("COMMIT")
        return "", 204

    @app.post("/api/my/verify")
    def verify():
        data = request.get_json(silent=True)
        items = data.get("items") if isinstance(data, dict) else None
        if not isinstance(items, list) or len(items) > 50:
            return fail(400, "items must be a list of up to 50 {id, token} objects.")
        db, valid = get_db(), []
        for it in items:
            if not isinstance(it, dict) or not isinstance(it.get("id"), int) or not isinstance(it.get("token"), str):
                continue
            row = db.execute("SELECT token_hash FROM registrations WHERE id=?", (it["id"],)).fetchone()
            if row and hmac.compare_digest(row["token_hash"], hash_token(it["token"])):
                valid.append(it["id"])
        return jsonify({"valid": valid})

    # ---- admin
    @app.post("/api/admin/login")
    def admin_login():
        ip, now = request.remote_addr or "?", time.time()
        tries = [t for t in app.login_attempts.get(ip, []) if now - t < LOGIN_WINDOW]
        if len(tries) >= LOGIN_MAX:
            return fail(429, "Too many attempts. Try again in a few minutes.")
        data = request.get_json(silent=True)
        pw = data.get("password") if isinstance(data, dict) else None
        if not isinstance(pw, str) or not hmac.compare_digest(pw.encode(), app.config["ADMIN_PASSWORD"].encode()):
            app.login_attempts[ip] = tries + [now]
            record("anonymous", "admin_login_failed", ip)
            return fail(401, "Incorrect password.")
        app.login_attempts.pop(ip, None)
        session.clear()
        session["admin"] = True
        record("admin", "admin_login")
        return jsonify({"ok": True})

    @app.post("/api/admin/logout")
    def admin_logout():
        if session.get("admin"):
            record("admin", "admin_logout")
        session.clear()
        return jsonify({"ok": True})

    @app.get("/api/admin/registrations")
    @admin_required
    def admin_registrations():
        try:
            limit = min(max(int(request.args.get("limit", 200)), 1), 500)
            offset = max(int(request.args.get("offset", 0)), 0)
        except ValueError:
            return fail(400, "limit and offset must be numbers.")
        db = get_db()
        total = db.execute("SELECT COUNT(*) FROM registrations").fetchone()[0]
        rows = db.execute("""SELECT r.id, r.event_id, e.title AS event_title, r.name, r.email, r.student_id,
                                    r.year, r.department, r.created_at
                             FROM registrations r JOIN events e ON e.id=r.event_id
                             ORDER BY r.id DESC LIMIT ? OFFSET ?""", (limit, offset)).fetchall()
        return jsonify({"total": total, "limit": limit, "offset": offset, "registrations": [dict(r) for r in rows]})

    @app.delete("/api/admin/registrations/<int:rid>")
    @admin_required
    def admin_delete(rid):
        db = get_db()
        row = db.execute("SELECT * FROM registrations WHERE id=?", (rid,)).fetchone()
        if row is None:
            return fail(404, "Registration not found.")
        db.execute("BEGIN")
        db.execute("DELETE FROM registrations WHERE id=?", (rid,))
        record("admin", "admin_delete", f"registration {rid} ({row['student_id']}, event {row['event_id']})")
        db.execute("COMMIT")
        return "", 204

    @app.get("/api/admin/activity")
    @admin_required
    def admin_activity():
        rows = get_db().execute("SELECT actor,action,detail,created_at FROM activity_log ORDER BY id DESC LIMIT 30").fetchall()
        return jsonify({"activity": [dict(r) for r in rows]})

    @app.get("/api/admin/export/registrations.csv")
    @admin_required
    def export_regs():
        rows = get_db().execute("""SELECT e.title, e.date, e.time, e.venue, r.name, r.email, r.student_id, r.year,
                                          r.department, r.created_at
                                   FROM registrations r JOIN events e ON e.id=r.event_id ORDER BY r.id""").fetchall()
        return csv_response("registrations.csv",
                            ["Event", "Date", "Time", "Venue", "Name", "Email", "Student ID", "Year", "Department", "Registered at (UTC)"],
                            [tuple(r) for r in rows])

    @app.get("/api/admin/export/events.csv")
    @admin_required
    def export_events():
        names = ["Tech", "Music", "Drama", "Dance", "Sports", "Art & Design", "Business", "Cultural"]
        rows = []
        for e in get_db().execute(EVENTS_SQL).fetchall():
            left = max(0, e["capacity"] - e["registered"])
            status = "Sold out" if left == 0 else "Filling fast" if left <= e["capacity"] * .2 else "Open"
            rows.append((e["title"], names[e["category"]], e["date"], e["time"], e["venue"], e["organizer"],
                         e["capacity"], e["registered"], left, status))
        return csv_response("event-summary.csv",
                            ["Event", "Category", "Date", "Time", "Venue", "Organizer", "Capacity", "Filled", "Seats left", "Status"], rows)

    # ---- errors
    def wants_json():
        return request.path.startswith("/api/")

    @app.errorhandler(404)
    def not_found(_e):
        if wants_json():
            return fail(404, "Not found.")
        return render_template("error.html", code=404, title="Page not found",
                               message="The page you are looking for does not exist."), 404

    @app.errorhandler(405)
    def bad_method(_e):
        return fail(405, "Method not allowed.")

    @app.errorhandler(413)
    def too_big(_e):
        return fail(413, "Request body too large.")

    @app.errorhandler(500)
    def server_error(_e):
        if wants_json():
            return fail(500, "Something went wrong on the server.")
        return render_template("error.html", code=500, title="Server error",
                               message="Something went wrong. Please try again in a moment."), 500

    @app.cli.command("init-db")
    def init_db_cmd():
        """Create tables and seed demo data if empty."""
        init_db()
        print("Database ready:", app.config["DATABASE"])

    @app.cli.command("reset-db")
    def reset_db_cmd():
        """Drop everything and re-seed."""
        init_db(reset=True)
        print("Database reset and re-seeded:", app.config["DATABASE"])


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), debug=os.environ.get("FLASK_DEBUG") == "1")
