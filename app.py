"""Student Guidance Services Management System — Flask application.

Roles
-----
student    submit requests, track their own status and notifications
counselor  work the queue (priority lane first), triage, schedule, complete
admin      everything a counselor can do, plus the activity log and benchmark

DSA in the request path
-----------------------
* decision tree   classifies each request into a priority and a service lane
* hash tables     O(1) lookup by reference, queue number, or student ID
* binary min-heap urgent/elevated requests are served before routine ones
* FIFO queue      routine requests keep strict arrival order
* merge sort      every ordered listing (priority, then arrival)
* binary search   lookup over the sorted directory
"""

from __future__ import annotations

import csv
import hashlib
import hmac
import io
import os
import random
import re
import sqlite3
import threading
import time
from datetime import date, datetime, timedelta
from functools import wraps
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

# Vercel mounts the project bundle read-only; SQLite must live in /tmp there.
# Set before importing database, which resolves its path at import time.
if os.environ.get("VERCEL"):
    os.environ.setdefault("GUIDANCE_DB", "/tmp/guidance.db")
    os.environ.setdefault("FLASK_SECRET_KEY", "guidance-demo-secret-2026")

from flask import Flask, jsonify, redirect, render_template, request, session, url_for

import accounts
import approvals
import authx
import casework
import comms
import i18n
import integrations
import database as db
from decision_tree import LANES, PRIORITY_LABELS, SERVICE_TYPES, triage_request
from dsa_core import HashTable, PriorityScheduler, binary_search, binary_search_index, merge_sort

APP_TITLE = "Student Guidance Services"
STAFF_ROLES = ("counselor", "admin")
WAITING_STATUS = "New"
STATUSES = ["New", "In Review", "Scheduled", "Completed", "Cancelled"]

#: Programs offered by the school, mirrored from the sample dataset.
PROGRAMS = ["BSA", "BSCRIM", "BSBA", "BEED", "BSED", "BSIS", "BSHM", "BSCS"]
YEAR_LEVELS = ["1st Year", "2nd Year", "3rd Year", "4th Year"]

#: Staff sign-in (counselor and admin) needs a second factor: the shared office
#: access code. Same convention as the registrar console (admin / admin123 + 2026).
STAFF_ACCESS_CODE = os.environ.get("GUIDANCE_STAFF_CODE", "2026")
ADMIN_ACCESS_CODE = STAFF_ACCESS_CODE  # kept for older callers and tests

#: Short names typed on the login screen resolve to the seeded demo accounts.
LOGIN_ALIASES = {
    "admin": "admin@guidance.edu",
    "counselor": "counselor@guidance.edu",
    "student": "student@guidance.edu",
    "guardian": "guardian@guidance.edu",
}

#: Sign-up guard: a burst of attempts from one address is refused, not queued.
SIGNUP_WINDOW_SECONDS = 600
SIGNUP_MAX_ATTEMPTS = int(os.environ.get("GUIDANCE_SIGNUP_LIMIT", "10"))
SIGNUP_ATTEMPTS: Dict[str, List[float]] = {}
SIGNUP_LOCK = threading.Lock()

EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
NAME_PATTERN = re.compile(r"^[A-Za-zÑñÀ-ÿ .'\-]{2,80}$")
STUDENT_ID_PATTERN = re.compile(r"^\d{4}-\d{4}$")

#: Legal status transitions. The UI only renders these, and the server enforces
#: them too, so a crafted request cannot move a record backwards silently.
TRANSITIONS = {
    "New": {"In Review", "Cancelled"},
    "In Review": {"Scheduled", "Completed", "Cancelled", "New"},
    "Scheduled": {"Completed", "Cancelled", "In Review", "New"},
    "Completed": {"New"},
    "Cancelled": {"New"},
}


def _as_bool(value: Any) -> bool:
    """Accept real booleans and the string forms a form post can send."""
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return bool(value)

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("FLASK_SECRET_KEY", "guidance-dev-secret-change-me")
app.config["JSON_SORT_KEYS"] = False
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0


def _logo_file() -> str:
    """Return the brand-mark filename inside /static, whatever its extension."""
    static_dir = Path(app.static_folder or "static")
    for candidate in sorted(static_dir.glob("logo.*")):
        return candidate.name
    return "logo.svg"


LOGO_FILE = _logo_file()
NOTICE_TICKER = "Fresh guidance updates load automatically — no refresh needed."

state_lock = threading.RLock()
scheduler = PriorityScheduler()
hash_by_reference = HashTable(initial_capacity=64)
hash_by_queue = HashTable(initial_capacity=64)
hash_by_student = HashTable(initial_capacity=64)
records: List[Dict[str, Any]] = []


# ---------------------------------------------------------------------------
# In-memory mirror of the database
# ---------------------------------------------------------------------------


def rebuild_dsa() -> None:
    """Rebuild every in-memory index from SQLite (single source of truth)."""
    global scheduler, hash_by_reference, hash_by_queue, hash_by_student, records
    rows = db.list_requests()
    scheduler = PriorityScheduler()
    hash_by_reference = HashTable(initial_capacity=max(64, len(rows) * 2))
    hash_by_queue = HashTable(initial_capacity=max(64, len(rows) * 2))
    hash_by_student = HashTable(initial_capacity=max(64, len(rows) * 2))

    # Rebuild in chronological order so arrival order matches the database.
    ordered = merge_sort(rows, key_func=lambda record: record["id"])
    records = ordered
    for record in ordered:
        hash_by_reference.insert(record["reference"], record)
        hash_by_queue.insert(record["queue_no"], record)
        hash_by_student.insert(record["student_id"], record)
        if record["status"] == WAITING_STATUS:
            scheduler.enqueue(record)


def _request_or_none(reference: str) -> Optional[Dict[str, Any]]:
    key = (reference or "").strip().upper()
    return (
        hash_by_reference.get(key)
        or hash_by_queue.get(key)
        or next((record for record in records if record["student_id"] == key), None)
    )


# ---------------------------------------------------------------------------
# Auth helpers
# ---------------------------------------------------------------------------


SESSION_FIELDS = (
    "id", "full_name", "email", "role", "student_id", "program",
    "year_level", "campus", "lifecycle", "birthdate", "phone", "email_verified",
    "language", "session_epoch",
)


def current_user() -> Optional[Dict[str, Any]]:
    """Return the signed-in user, refreshed from the database.

    A session snapshot would keep a deactivated, graduated, or merged account
    working until sign-out. Re-reading the row means an admin change takes
    effect on the very next request.
    """
    if not authx.touch_session(session):
        return None
    cached = session.get("user")
    if not cached:
        return None
    fresh = db.get_user_by_id(cached.get("id"))
    if fresh is None or (fresh.get("lifecycle") or "active") in ("merged", "withdrawn"):
        session.clear()
        return None
    cached_epoch = cached.get("session_epoch")
    fresh_epoch = int(fresh.get("session_epoch") or 0)
    if cached_epoch is not None and int(cached_epoch) != fresh_epoch:
        # A password reset or change bumps the epoch and ends every old session.
        session.clear()
        return None
    user = {field: fresh.get(field, "") for field in SESSION_FIELDS}
    session["user"] = user
    return user


def login_required(view: Callable) -> Callable:
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not current_user():
            if request.path.startswith("/api/"):
                return jsonify({"error": "Sign in required."}), 401
            return redirect(url_for("login_page", next=request.path))
        return view(*args, **kwargs)

    return wrapped


def staff_required(view: Callable) -> Callable:
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = current_user()
        if not user:
            return jsonify({"error": "Sign in required."}), 401
        if user["role"] not in STAFF_ROLES:
            return jsonify({"error": "Guidance staff access only."}), 403
        return view(*args, **kwargs)

    return wrapped


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------


@app.route("/login")
def login_page():
    return render_template(
        "login.html",
        title=APP_TITLE,
        logo=LOGO_FILE,
        notices=public_notices(),
        accounts=[
            {"email": "student@guidance.edu", "password": "student123", "label": "Student", "code": ""},
            {"email": "guardian@guidance.edu", "password": "guardian123", "label": "Guardian", "code": ""},
            {"email": "counselor@guidance.edu", "password": "counselor123", "label": "Counselor", "code": STAFF_ACCESS_CODE},
            {"email": "admin@guidance.edu", "password": "admin123", "label": "Admin", "code": ADMIN_ACCESS_CODE},
        ],
    )


@app.route("/signup")
def signup_page():
    return render_template(
        "signup.html",
        title=APP_TITLE,
        logo=LOGO_FILE,
        notices=public_notices(),
        programs=PROGRAMS,
        year_levels=YEAR_LEVELS,
    )


@app.route("/")
@login_required
def index():
    user = current_user()
    if user["role"] == "guardian":
        return redirect(url_for("guardian_page"))
    return render_template(
        "index.html",
        title=APP_TITLE,
        logo=LOGO_FILE,
        user=user,
        is_staff=user["role"] in STAFF_ROLES,
        is_admin=user["role"] == "admin",
        services=SERVICE_TYPES,
        statuses=STATUSES,
        priorities=PRIORITY_LABELS,
        csrf_token=authx.ensure_csrf(session),
        brand_name=i18n.setting("brand_name"),
        office_hours=i18n.setting("office_hours"),
        language=i18n.get_language(user),
    )


@app.route("/favicon.ico")
def favicon():
    return redirect(url_for("static", filename=LOGO_FILE))


@app.route("/auth/login", methods=["POST"])
def auth_login():
    payload = request.get_json(silent=True) or request.form
    email = str(payload.get("email", "")).strip().lower()
    email = LOGIN_ALIASES.get(email, email)
    password = str(payload.get("password", ""))
    access_code = str(payload.get("access_code", "")).strip()
    totp_code = str(payload.get("totp_code", "")).strip()
    ip = request.headers.get("X-Forwarded-For", request.remote_addr or "unknown").split(",")[0].strip()

    locked = authx.lockout_remaining(email, ip)
    if locked:
        return (
            jsonify(
                {
                    "error": (
                        f"Too many failed attempts. Try again in {max(1, locked // 60)} minute(s), "
                        "or ask the guidance office for a reset link."
                    ),
                    "retry_after": locked,
                }
            ),
            423,
        )

    user = db.get_user_by_email(email)
    if user is None or not db.verify_password(password, user["password_hash"]):
        still_locked = authx.record_failure(email, ip)
        body = {"error": "Wrong email or password."}
        if still_locked:
            body = {
                "error": "Too many failed attempts. This account is locked for a few minutes.",
                "retry_after": still_locked,
            }
            return jsonify(body), 423
        return jsonify(body), 401
    # Staff sign in with the shared office code, like the registrar console.
    if user["role"] in STAFF_ROLES:
        if not access_code:
            return jsonify({
                "error": "Staff sign-in needs the office access code.",
                "requires_code": True,
            }), 401
        if not hmac.compare_digest(access_code, STAFF_ACCESS_CODE):
            return jsonify({
                "error": "Wrong office access code.",
                "requires_code": True,
            }), 401

    if authx.totp_required(user):
        if not totp_code:
            return jsonify({
                "error": "Enter the six-digit code from your authenticator.",
                "requires_totp": True,
            }), 401
        if not authx.verify_totp(user.get("totp_secret", ""), totp_code):
            authx.record_failure(email, ip)
            return jsonify({
                "error": "That authenticator code is not valid.",
                "requires_totp": True,
            }), 401

    if (user.get("lifecycle") or "active") == "withdrawn":
        return jsonify({
            "error": "This account is deactivated. Ask the guidance office to restore it."
        }), 403

    authx.clear_failures(email, ip)
    session.clear()
    session["user"] = {
        "id": user["id"],
        "full_name": user["full_name"],
        "email": user["email"],
        "role": user["role"],
        "student_id": user["student_id"],
        "program": user["program"],
        "year_level": user["year_level"],
        "campus": user.get("campus", ""),
        "lifecycle": user.get("lifecycle", "active"),
        "email_verified": user.get("email_verified", 1),
        "language": user.get("language", "en"),
        "session_epoch": int(user.get("session_epoch") or 0),
    }
    db.append_audit(actor=user["email"], action="LOGIN", detail=f"role={user['role']}")
    return jsonify({"message": f"Welcome, {user['full_name']}!", "redirect": "/"})


# ---------------------------------------------------------------------------
# Student self-registration
# ---------------------------------------------------------------------------


def _signup_throttled(key: str) -> bool:
    """True when this address has used up its sign-up attempts for the window."""
    now = time.monotonic()
    with SIGNUP_LOCK:
        bucket = [stamp for stamp in SIGNUP_ATTEMPTS.get(key, []) if now - stamp < SIGNUP_WINDOW_SECONDS]
        if len(bucket) >= SIGNUP_MAX_ATTEMPTS:
            SIGNUP_ATTEMPTS[key] = bucket
            return True
        bucket.append(now)
        SIGNUP_ATTEMPTS[key] = bucket
    return False


def _signup_error(field: str, message: str, status: int = 400):
    return jsonify({"error": message, "field": field}), status


def _validate_signup(payload) -> Dict[str, str]:
    """Clean the sign-up payload or raise ``ValueError`` with a field name.

    Raises a tuple through ``ValueError.args`` so the caller can rebuild the
    exact 400 response; keeping the rules in one place means the browser and the
    server can never disagree about what is acceptable.
    """
    full_name = " ".join(str(payload.get("full_name", "")).split())
    email = str(payload.get("email", "")).strip().lower()
    student_id = str(payload.get("student_id", "")).strip()
    program = str(payload.get("program", "")).strip().upper()
    year_level = str(payload.get("year_level", "")).strip()
    password = str(payload.get("password", ""))
    confirm = str(payload.get("confirm_password", password))

    if not NAME_PATTERN.match(full_name):
        raise ValueError("full_name", "Enter your full name (letters, spaces, and . ' - only).")
    if not EMAIL_PATTERN.match(email):
        raise ValueError("email", "Enter a valid email address, for example 2025-0001@my.cmdi.edu.ph.")
    # Phones often submit only digits because the keypad has no dash.
    digits_only = re.sub(r"\D", "", student_id)
    if len(digits_only) == 8:
        student_id = f"{digits_only[:4]}-{digits_only[4:]}"
    if not STUDENT_ID_PATTERN.match(student_id):
        raise ValueError("student_id", "Use the school ID format 2025-0001.")
    if program not in PROGRAMS:
        raise ValueError("program", f"Choose your program: {', '.join(PROGRAMS)}.")
    if year_level not in YEAR_LEVELS:
        raise ValueError("year_level", f"Choose your year level: {', '.join(YEAR_LEVELS)}.")
    if len(password) < 8:
        raise ValueError("password", "Password must be at least 8 characters.")
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise ValueError("password", "Password needs at least one letter and one number.")
    if password != confirm:
        raise ValueError("confirm_password", "The two passwords do not match.")

    return {
        "full_name": full_name,
        "email": email,
        "student_id": student_id,
        "program": program,
        "year_level": year_level,
        "password": password,
    }


@app.route("/auth/signup", methods=["POST"])
def auth_signup():
    address = request.headers.get("X-Forwarded-For", request.remote_addr or "unknown")
    address = address.split(",")[0].strip()
    if _signup_throttled(address):
        return _signup_error(
            "email",
            "Too many sign-up attempts from this device. Wait ten minutes, or visit the guidance office.",
            429,
        )

    payload = request.get_json(silent=True) or request.form
    try:
        fields = _validate_signup(payload)
    except ValueError as exc:
        field, message = exc.args[0], exc.args[1]
        return _signup_error(str(field), str(message))

    if db.email_exists(fields["email"]):
        return _signup_error(
            "email",
            "That email already has an account. Sign in instead, or use a different email.",
            409,
        )
    if db.student_id_exists(fields["student_id"]):
        return _signup_error(
            "student_id",
            "That student ID is already registered. Sign in, or visit the guidance office to recover it.",
            409,
        )

    try:
        user = db.create_user(
            full_name=fields["full_name"],
            email=fields["email"],
            password=fields["password"],
            role="student",  # never read from the request: no self-promotion
            student_id=fields["student_id"],
            program=fields["program"],
            year_level=fields["year_level"],
            email_verified=False,
        )
    except sqlite3.IntegrityError:
        return _signup_error(
            "email", "That email was just registered. Sign in instead.", 409
        )

    verify_token = authx.issue_token(user["id"], "email-verify", minutes=60 * 24)
    db.append_audit(
        actor=user["email"],
        action="SIGNUP",
        detail=f"role=student program={user['program']} student_id={user['student_id']}",
    )
    db.insert_notification(
        user_id=user["id"],
        title="Welcome to Student Guidance Services",
        message=(
            "Your account is ready. Submit your first request from the dashboard and "
            "watch the notification bar for updates."
        ),
    )

    session.clear()
    session["user"] = {
        "id": user["id"],
        "full_name": user["full_name"],
        "email": user["email"],
        "role": user["role"],
        "student_id": user["student_id"],
        "program": user["program"],
        "year_level": user["year_level"],
    }
    return (
        jsonify(
            {
                "message": f"Account created. Welcome, {user['full_name'].split()[0]}!",
                "redirect": "/",
                "user": session["user"],
                "verify_token": verify_token,
                "verify_url": f"/verify-email?token={verify_token}",
            }
        ),
        201,
    )


@app.route("/auth/logout")
def auth_logout():
    session.clear()
    return redirect(url_for("login_page"))# ---------------------------------------------------------------------------
# Public notices (no session)
# ---------------------------------------------------------------------------


def public_notices() -> List[Dict[str, str]]:
    return [
        {
            "title": "Guidance office hours",
            "message": "Monday to Friday, 8:00 AM – 5:00 PM. Walk-ins are accepted until 4:30 PM.",
        },
        {
            "title": "Need urgent help?",
            "message": "For safety or crisis concerns, approach the Guidance Office immediately — no appointment needed.",
        },
        {
            "title": "Document requests",
            "message": "Good Moral and Certificate of Enrollment requests are released within three (3) working days.",
        },
    ]


@app.route("/api/public/notices")
def api_public_notices():
    items = public_notices()
    return jsonify({"ok": True, "count": len(items), "items": items})


@app.route("/monitor")
def monitor_page():
    return render_template(
        "monitor.html", title=APP_TITLE, logo=LOGO_FILE, notices=public_notices()
    )


@app.route("/api/public/queue")
def api_public_queue():
    """Lobby monitor feed: queue numbers only, never student names."""
    with state_lock:
        snapshot = scheduler.snapshot()
        serving = [
            record
            for record in records
            if record["status"] in ("In Review", "Scheduled")
        ]
        serving = merge_sort(serving, key_func=lambda record: record["updated_at"], reverse=True)
        next_up = (snapshot["priority_lane"] + snapshot["routine_lane"])[:5]
        waiting = len(snapshot["priority_lane"]) + len(snapshot["routine_lane"])

    payload = {
        "ok": True,
        "now_serving": (
            {
                "queue_no": serving[0]["queue_no"],
                "service_type": serving[0]["service_type"],
                "status": serving[0]["status"],
            }
            if serving
            else None
        ),
        "next": [
            {"queue_no": record["queue_no"], "service_type": record["service_type"]}
            for record in next_up
        ],
        "waiting": waiting,
        "office": {"name": "Guidance Office", "hours": "8:00 AM – 5:00 PM, Monday to Friday"},
        "server_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    return jsonify(payload)


# ---------------------------------------------------------------------------
# Requests
# ---------------------------------------------------------------------------


def serialize(record: Dict[str, Any], *, include_trace: bool = False) -> Dict[str, Any]:
    payload = {
        "id": record["id"],
        "reference": record["reference"],
        "queue_no": record["queue_no"],
        "student_id": record["student_id"],
        "student_name": record["student_name"],
        "program": record.get("program", ""),
        "year_level": record.get("year_level", ""),
        "service_type": record["service_type"],
        "concern": record.get("concern", ""),
        "priority_level": record["priority_level"],
        "priority_label": record["priority_label"],
        "lane": record.get("triage_lane", ""),
        "lane_label": LANES.get(record.get("triage_lane", ""), record.get("triage_lane", "")),
        "status": record["status"],
        "counselor": record.get("counselor", ""),
        "scheduled_date": record.get("scheduled_date", ""),
        "scheduled_time": record.get("scheduled_time", ""),
        "created_at": record.get("created_at", ""),
        "updated_at": record.get("updated_at", ""),
        "user_id": record.get("user_id"),
        "campus": record.get("campus", ""),
    }
    if include_trace:
        payload["triage_path"] = record.get("triage_path", [])
    return payload


@app.route("/api/requests", methods=["GET", "POST"])
@login_required
def api_requests():
    user = current_user()
    if user["role"] == "guardian":
        return jsonify({"error": "Guardian accounts are read-only. Use the guardian portal."}), 403
    if request.method == "GET":
        if user["role"] in STAFF_ROLES:
            items = [serialize(record) for record in records]
        else:
            items = [serialize(record) for record in records if record.get("user_id") == user["id"]]
        ordered = merge_sort(
            items,
            key_func=lambda item: (item["priority_level"], item["created_at"]),
        )
        return jsonify({"ok": True, "count": len(ordered), "items": ordered})

    if user["role"] in STAFF_ROLES:
        return jsonify({"error": "Staff accounts create requests on the student portal."}), 403

    payload = request.get_json(silent=True) or {}
    service_type = str(payload.get("service_type", "")).strip()
    if user["role"] == "guardian":
        return jsonify({"error": "Guardian accounts are read-only. Ask the student to submit."}), 403
    if not casework.lifecycle_allows(user, service_type):
        return (
            jsonify(
                {
                    "error": (
                        "Your account is graduated or inactive for counselling. "
                        "You can still request a certificate."
                    )
                }
            ),
            409,
        )
    if service_type not in SERVICE_TYPES:
        return jsonify({"error": "Choose a valid guidance service."}), 400

    concern = str(payload.get("concern", "")).strip()
    if not concern:
        return jsonify({"error": "Describe your concern or purpose in one sentence."}), 400

    try:
        days = int(payload.get("days_to_deadline", 30))
    except (TypeError, ValueError):
        return jsonify({"error": "Days to deadline must be a number."}), 400
    days = max(0, min(days, 365))

    crisis = _as_bool(payload.get("crisis_flag", False))
    graduating = _as_bool(payload.get("graduating", False))

    triage = triage_request(
        service_type=service_type,
        crisis_flag=crisis,
        graduating=graduating,
        days_to_deadline=days,
    )

    with state_lock:
        record = db.create_request(
            user_id=user["id"],
            student_id=user.get("student_id") or f"S-{user['id']:04d}",
            student_name=user["full_name"],
            service_type=service_type,
            program=user.get("program", ""),
            year_level=user.get("year_level", ""),
            concern=concern,
            crisis_flag=crisis,
            graduating=graduating,
            days_to_deadline=days,
            priority_level=triage.priority_level,
            priority_label=triage.priority_label,
            triage_lane=triage.lane,
            triage_path=triage.path,
            campus=user.get("campus", ""),
        )
        db.insert_notification(
            user_id=user["id"],
            request_id=record["id"],
            reference=record["reference"],
            title=f"Request received — {record['reference']}",
            message=(
                f"Queue number {record['queue_no']}. Triaged as "
                f"{record['priority_label']} ({record['priority_label']}). "
                f"Lane: {LANES.get(record['triage_lane'], record['triage_lane'])}."
            ),
        )
        comms.notify_user(
            user["id"],
            record["reference"],
            f"Request received — {record['reference']}",
            f"Your queue number is {record['queue_no']}. Watch the notification bar for updates.",
        )
        integrations.emit(
            "request.created",
            record["reference"],
            {"reference": record["reference"], "queue_no": record["queue_no"],
             "service_type": record["service_type"], "priority_level": record["priority_level"]},
        )
        db.append_audit(
            actor=user["email"],
            action="REQUEST_CREATED",
            reference=record["reference"],
            detail=f"priority={triage.priority_level} lane={triage.lane}",
        )
        rebuild_dsa()

    return (
        jsonify(
            {
                "message": f"Request submitted. Your queue number is {record['queue_no']}.",
                "record": serialize(record, include_trace=True),
            }
        ),
        201,
    )


@app.route("/api/requests/<reference>", methods=["GET"])
@login_required
def api_request_detail(reference: str):
    user = current_user()
    record = _request_or_none(reference)
    if record is None:
        return jsonify({"error": "Reference not found. Check the code and try again."}), 404
    if user["role"] not in STAFF_ROLES and record.get("user_id") != user["id"]:
        return jsonify({"error": "That request belongs to another student."}), 403
    return jsonify({"ok": True, "record": serialize(record, include_trace=True)})


@app.route("/api/requests/<reference>/status", methods=["POST"])
@staff_required
def api_update_status(reference: str):
    payload = request.get_json(silent=True) or {}
    body, code = apply_status_change(reference, payload, current_user())
    return jsonify(body), code


def apply_status_change(reference: str, payload: Dict[str, Any], user: Dict[str, Any]):
    """Shared by the browser console and the integration API.

    Returns a ``(body, status_code)`` pair so both callers can respond the same
    way without duplicating the state machine or the gates.
    """
    new_status = str(payload.get("status", "")).strip()
    if new_status not in STATUSES:
        return {"error": f"Status must be one of: {', '.join(STATUSES)}."}, 400

    with state_lock:
        record = _request_or_none(reference)
        if record is None:
            return {"error": "Reference not found."}, 404
        old_status = record["status"]
        if new_status == old_status:
            return {"message": "No change.", "record": serialize(record)}, 200
        allowed = TRANSITIONS.get(old_status, set())
        if new_status not in allowed:
            return {
                "error": (
                    f"{old_status} cannot move straight to {new_status}. "
                    f"Allowed from here: {', '.join(sorted(allowed)) or 'none'}."
                )
            }, 409

        if new_status == "Scheduled":
            minor_block = accounts.minor_consent_blocker(record)
            if minor_block:
                return {"error": minor_block["message"], "blockers": [minor_block]}, 409

        if payload.get("counselor") and str(payload["counselor"]).strip() != record.get("counselor"):
            target = str(payload["counselor"]).strip()
            caseload = accounts.caseload_blocker(target, record["reference"])
            if caseload and not (
                user["role"] == "admin" and str(payload.get("override_reason", "")).strip()
            ):
                return {"error": caseload["message"], "blockers": [caseload]}, 409
            if caseload and user["role"] == "admin":
                db.append_audit(
                    actor=user["email"],
                    action="CASELOAD_OVERRIDE",
                    reference=record["reference"],
                    detail=str(payload.get("override_reason", "")).strip(),
                )

        if new_status == "Completed":
            blockers = casework.completion_blockers(record["reference"])
            if blockers:
                return {"error": blockers[0]["message"], "blockers": blockers}, 409

        fields: Dict[str, Any] = {"status": new_status}
        if payload.get("counselor"):
            fields["counselor"] = str(payload["counselor"]).strip()
        if payload.get("scheduled_date"):
            fields["scheduled_date"] = str(payload["scheduled_date"]).strip()
        if payload.get("scheduled_time"):
            fields["scheduled_time"] = str(payload["scheduled_time"]).strip()
        if payload.get("notes"):
            fields["notes"] = str(payload["notes"]).strip()

        updated = db.update_request(record["reference"], fields)
        assert updated is not None

        titles = {
            "New": "Request reopened",
            "In Review": "Your request is being reviewed",
            "Scheduled": "Schedule confirmed",
            "Completed": "Request completed",
            "Cancelled": "Request cancelled",
        }
        messages = {
            "New": f"{record['reference']} is back in the waiting queue.",
            "In Review": f"{record['reference']} is now with {updated.get('counselor') or 'the guidance staff'}.",
            "Scheduled": (
                f"{record['reference']} is scheduled on "
                f"{updated.get('scheduled_date') or 'the agreed date'} "
                f"{updated.get('scheduled_time') or ''}."
            ).strip(),
            "Completed": f"{record['reference']} is complete. You may claim or follow up at the Guidance Office.",
            "Cancelled": f"{record['reference']} was cancelled. Visit the Guidance Office if this is a mistake.",
        }
        db.insert_notification(
            user_id=updated.get("user_id"),
            request_id=updated["id"],
            reference=updated["reference"],
            title=titles[new_status],
            message=messages[new_status],
        )
        comms.notify_user(
            updated.get("user_id"),
            updated["reference"],
            titles[new_status],
            messages[new_status],
        )
        db.append_audit(
            actor=user["email"],
            action="STATUS_CHANGED",
            reference=record["reference"],
            detail=f"{old_status} -> {new_status}",
        )
        integrations.emit(
            "request.status_changed",
            record["reference"],
            {"reference": record["reference"], "from": old_status, "to": new_status},
        )
        rebuild_dsa()

    return {
        "message": f"{record['reference']} is now {new_status}.",
        "record": serialize(updated),
    }, 200


# ---------------------------------------------------------------------------
# Queue
# ---------------------------------------------------------------------------


def _queue_payload() -> Dict[str, Any]:
    snapshot = scheduler.snapshot()
    return {
        "priority_lane": [serialize(record) for record in snapshot["priority_lane"]],
        "routine_lane": [serialize(record) for record in snapshot["routine_lane"]],
        "waiting_total": len(snapshot["priority_lane"]) + len(snapshot["routine_lane"]),
    }


@app.route("/api/queue")
@staff_required
def api_queue():
    with state_lock:
        payload = _queue_payload()
    return jsonify({"ok": True, **payload})


@app.route("/api/queue/call-next", methods=["POST"])
@staff_required
def api_call_next():
    user = current_user()
    with state_lock:
        caseload = accounts.caseload_blocker(user["full_name"])
        if caseload:
            return jsonify({"error": caseload["message"], "blockers": [caseload]}), 409
        candidate = scheduler.call_next(lambda record: record["status"] == WAITING_STATUS)
        if candidate is None:
            return jsonify({"error": "No waiting requests in the queue."}), 409
        updated = db.update_request(
            candidate["reference"],
            {"status": "In Review", "counselor": user["full_name"]},
        )
        assert updated is not None
        db.insert_notification(
            user_id=updated.get("user_id"),
            request_id=updated["id"],
            reference=updated["reference"],
            title="Now serving",
            message=f"{updated['queue_no']} is being reviewed by {user['full_name']}.",
        )
        db.append_audit(
            actor=user["email"],
            action="CALL_NEXT",
            reference=updated["reference"],
            detail=f"priority={updated['priority_level']}",
        )
        rebuild_dsa()
    return jsonify({"message": f"Serving {updated['queue_no']}.", "record": serialize(updated)})


# ---------------------------------------------------------------------------
# Search, summary, benchmark
# ---------------------------------------------------------------------------


@app.route("/api/search")
@staff_required
def api_search():
    query = str(request.args.get("q", "")).strip()
    if not query:
        return jsonify({"error": "Type a reference, queue number, or student ID."}), 400
    key = query.upper()
    record = (
        hash_by_reference.get(key)
        or hash_by_queue.get(key)
        or hash_by_student.get(key)
    )
    if record is None:
        matches = [
            item
            for item in records
            if key in item["student_name"].upper() or key in item["reference"] or key in item["student_id"]
        ]
        return jsonify({"ok": True, "count": len(matches), "items": [serialize(item) for item in matches]})
    return jsonify({"ok": True, "count": 1, "items": [serialize(record, include_trace=True)]})


@app.route("/api/summary")
@staff_required
def api_summary():
    counts = db.request_counts()
    service_totals: Dict[str, int] = {}
    priority_totals: Dict[str, int] = {}
    for record in records:
        service_totals[record["service_type"]] = service_totals.get(record["service_type"], 0) + 1
        priority_totals[record["priority_label"]] = priority_totals.get(record["priority_label"], 0) + 1

    services = [
        {"service": name, "total": total}
        for name, total in service_totals.items()
    ]
    services = merge_sort(services, key_func=lambda item: (-item["total"], item["service"]))
    hash_stats = hash_by_reference.stats()
    queue = _queue_payload()
    return jsonify(
        {
            "ok": True,
            "counts": counts,
            "services": services,
            "priorities": priority_totals,
            "hash": hash_stats,
            "waiting_total": len(queue["priority_lane"]) + len(queue["routine_lane"]),
        }
    )


@app.route("/api/dashboard")
@login_required
def api_dashboard():
    """Aggregates for the console charts, scoped to the signed-in role."""
    user = current_user()
    staff = user["role"] in STAFF_ROLES
    scoped = records if staff else [r for r in records if r.get("user_id") == user["id"]]

    status_totals: Dict[str, int] = {status: 0 for status in STATUSES}
    priority_totals: Dict[str, int] = {"P1": 0, "P2": 0, "P3": 0}
    service_totals: Dict[str, int] = {}
    counselor_totals: Dict[str, int] = {}
    days = [(date.today() - timedelta(days=offset)).isoformat() for offset in range(13, -1, -1)]
    trend = {day: 0 for day in days}
    served_hours: List[float] = []

    for record in scoped:
        status_totals[record["status"]] = status_totals.get(record["status"], 0) + 1
        label = "P" + str(record["priority_level"])
        priority_totals[label] = priority_totals.get(label, 0) + 1
        service_totals[record["service_type"]] = service_totals.get(record["service_type"], 0) + 1
        if staff:
            who = record.get("counselor") or "Unassigned"
            counselor_totals[who] = counselor_totals.get(who, 0) + 1
        day = str(record.get("created_at", ""))[:10]
        if day in trend:
            trend[day] += 1
        if record["status"] == "Completed":
            try:
                started = datetime.strptime(record["created_at"], "%Y-%m-%d %H:%M:%S")
                finished = datetime.strptime(record["updated_at"], "%Y-%m-%d %H:%M:%S")
                served_hours.append(max(0.0, (finished - started).total_seconds() / 3600.0))
            except (ValueError, TypeError):
                pass

    services = merge_sort(
        [{"service": name, "total": total} for name, total in service_totals.items()],
        key_func=lambda item: (-item["total"], item["service"]),
    )
    counselors = merge_sort(
        [{"counselor": name, "total": total} for name, total in counselor_totals.items()],
        key_func=lambda item: (-item["total"], item["counselor"]),
    )
    latest = merge_sort(
        [serialize(record) for record in scoped],
        key_func=lambda item: item["created_at"],
        reverse=True,
    )[:5]
    average_serve = round(sum(served_hours) / len(served_hours), 1) if served_hours else 0.0

    return jsonify(
        {
            "ok": True,
            "scope": "staff" if staff else "student",
            "counts": status_totals,
            "total": len(scoped),
            "priorities": priority_totals,
            "services": services,
            "counselors": counselors,
            "trend": [{"date": day, "total": total} for day, total in trend.items()],
            "average_serve_hours": average_serve,
            "completed": status_totals.get("Completed", 0),
            "latest": latest,
            "server_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
    )


@app.route("/api/requests/<reference>/timeline")
@login_required
def api_request_timeline(reference: str):
    """Everything that happened to one request: triage, audit trail, messages."""
    user = current_user()
    record = _request_or_none(reference)
    if record is None:
        return jsonify({"error": "Reference not found. Check the code and try again."}), 404
    if user["role"] not in STAFF_ROLES and record.get("user_id") != user["id"]:
        return jsonify({"error": "That request belongs to another student."}), 403

    events = db.list_audit(limit=200, reference=record["reference"], db_path=db.DB_PATH)
    events = [
        {
            "kind": "audit",
            "action": item["action"],
            "detail": item["detail"],
            "actor": item["actor"],
            "created_at": item["created_at"],
        }
        for item in events
    ]
    notes = db.list_notifications(
        user_id=record.get("user_id"), reference=record["reference"], limit=50
    )
    events += [
        {
            "kind": "notification",
            "action": item["title"],
            "detail": item["message"],
            "actor": "system",
            "created_at": item["created_at"],
        }
        for item in notes
    ]
    events = merge_sort(events, key_func=lambda item: item["created_at"])

    return jsonify(
        {
            "ok": True,
            "record": serialize(record, include_trace=True),
            "events": events,
            "event_count": len(events),
        }
    )


@app.route("/api/export/requests.csv")
@login_required
def export_requests_csv():
    """Download the list the signed-in user is allowed to see, as CSV."""
    user = current_user()
    if user["role"] in STAFF_ROLES:
        scoped = records
    else:
        scoped = [r for r in records if r.get("user_id") == user["id"]]

    # The same filters the Requests view uses, so an export matches the screen.
    status_filter = (request.args.get("status") or "").strip()
    priority_filter = (request.args.get("priority") or "").strip()
    query = (request.args.get("q") or "").strip().lower()
    if status_filter and status_filter != "all":
        scoped = [r for r in scoped if r["status"] == status_filter]
    if priority_filter and priority_filter != "all":
        scoped = [r for r in scoped if str(r["priority_level"]) == priority_filter]
    if query:
        scoped = [
            r for r in scoped
            if query in " ".join(
                str(r.get(key, "")) for key in
                ("reference", "queue_no", "student_id", "student_name", "service_type", "status")
            ).lower()
        ]
    filters = "&".join(
        part for part in (
            f"status={status_filter}" if status_filter and status_filter != "all" else "",
            f"priority={priority_filter}" if priority_filter and priority_filter != "all" else "",
            f"q={query}" if query else "",
        ) if part
    )

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "reference", "queue_no", "student_id", "student_name", "program",
            "service_type", "priority", "status", "counselor",
            "scheduled_date", "scheduled_time", "created_at", "updated_at",
        ]
    )
    for record in scoped:
        writer.writerow(
            [
                record["reference"], record["queue_no"], record["student_id"],
                record["student_name"], record.get("program", ""),
                record["service_type"], record["priority_label"], record["status"],
                record.get("counselor", ""), record.get("scheduled_date", ""),
                record.get("scheduled_time", ""), record.get("created_at", ""),
                record.get("updated_at", ""),
            ]
        )

    digest = hashlib.sha256(buffer.getvalue().encode("utf-8")).hexdigest()[:16]
    casework.record_export(user["email"], "requests.csv", filters, len(scoped), digest)
    db.append_audit(
        actor=user["email"],
        action="EXPORT",
        reference="requests.csv",
        detail=f"rows={len(scoped)} filters={filters or 'none'} sha256={digest}",
    )

    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    return (
        buffer.getvalue(),
        200,
        {
            "Content-Type": "text/csv; charset=utf-8",
            "Content-Disposition": f'attachment; filename="guidance-requests-{stamp}.csv"',
            "Cache-Control": "no-store",
        },
    )


@app.route("/api/benchmark", methods=["GET", "POST"])
@staff_required
def api_benchmark():
    sample = records[:]
    if not sample:
        return jsonify({"error": "No records loaded to benchmark."}), 409

    keys = [record["reference"] for record in sample]
    rng = random.Random(7)
    probes = [rng.choice(keys) for _ in range(min(2000, max(200, len(keys) * 4)))]

    table = HashTable(initial_capacity=max(64, len(sample) * 2))
    for record in sample:
        table.insert(record["reference"], record)

    start = time.process_time()
    for key in probes:
        table.get(key)
    hash_us = (time.process_time() - start) / len(probes) * 1e6

    ordered = merge_sort(sample, key_func=lambda record: record["reference"])
    sorted_keys = [record["reference"] for record in ordered]

    start = time.process_time()
    for key in probes:
        binary_search_index(sorted_keys, key)
    binary_us = (time.process_time() - start) / len(probes) * 1e6

    start = time.process_time()
    for key in probes:
        for record in sample:
            if record["reference"] == key:
                break
    linear_us = (time.process_time() - start) / len(probes) * 1e6

    return jsonify(
        {
            "ok": True,
            "records": len(sample),
            "probes": len(probes),
            "hash_us": round(hash_us, 3),
            "binary_us": round(binary_us, 3),
            "linear_us": round(linear_us, 3),
            "speedup": round(linear_us / hash_us, 1) if hash_us else None,
            "hash": table.stats(),
        }
    )


@app.route("/api/audit")
@staff_required
def api_audit():
    items = db.list_audit(limit=50)
    return jsonify({"ok": True, "count": len(items), "items": items})


# ---------------------------------------------------------------------------
# State and notifications
# ---------------------------------------------------------------------------


@app.route("/api/state")
@login_required
def api_state():
    user = current_user()
    with state_lock:
        if user["role"] in STAFF_ROLES:
            items = [serialize(record) for record in records]
            payload = {
                "ok": True,
                "scope": "staff",
                "user": user,
                "requests": merge_sort(
                    items, key_func=lambda item: (item["priority_level"], item["created_at"])
                ),
                "queue": _queue_payload(),
                "counts": db.request_counts(),
            }
        else:
            mine = [serialize(record) for record in records if record.get("user_id") == user["id"]]
            payload = {
                "ok": True,
                "scope": "student",
                "user": user,
                "requests": merge_sort(mine, key_func=lambda item: item["created_at"], reverse=True),
            }
    payload["server_time"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    return jsonify(payload)


@app.route("/api/notifications")
@login_required
def api_notifications():
    user = current_user()
    try:
        limit = int(request.args.get("limit", 20))
    except ValueError:
        limit = 20
    limit = max(1, min(limit, 50))

    if user["role"] in STAFF_ROLES:
        items = db.list_notifications(limit=limit)
        scope = "staff"
    else:
        items = db.list_notifications(user_id=user["id"], limit=limit)
        scope = "student"

    return jsonify(
        {
            "ok": True,
            "scope": scope,
            "count": len(items),
            "items": items,
            "server_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
    )


# ---------------------------------------------------------------------------
# Error handlers
# ---------------------------------------------------------------------------


@app.after_request
def no_cache_for_pages(response):
    """HTML is never cached, so a deploy or status change shows immediately."""
    if response.mimetype in ("text/html", "application/xhtml+xml"):
        response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault(
        "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
    )
    if os.environ.get("GUIDANCE_CSP", "report-only") == "enforce":
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
            "script-src 'self'; connect-src 'self'; form-action 'self'; frame-ancestors 'none'",
        )
    else:
        response.headers.setdefault(
            "Content-Security-Policy-Report-Only",
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
            "script-src 'self'; connect-src 'self'; form-action 'self'; frame-ancestors 'none'",
        )
    return response


@app.errorhandler(404)
def not_found(error):  # pragma: no cover - simple redirect
    if request.path.startswith("/api/"):
        return jsonify({"error": "Not found."}), 404
    return redirect(url_for("index"))


@app.errorhandler(500)
def server_error(error):  # pragma: no cover - last resort
    if request.path.startswith("/api/"):
        return jsonify({"error": "The server could not complete that action. Please retry."}), 500
    return render_template("login.html", title=APP_TITLE, notices=public_notices(), accounts=[]), 500


db.initialize()
casework.init_schema()
authx.init_schema()
comms.init_schema()
approvals.init_schema()
integrations.init_schema()
i18n.init_schema()
accounts.init_schema()
accounts.seed_demo_guardian()
authx.register(
    app,
    ctx={
        "current_user": current_user,
        "login_required": login_required,
        "staff_required": staff_required,
    },
)
comms.register(
    app,
    ctx={
        "current_user": current_user,
        "login_required": login_required,
        "staff_required": staff_required,
    },
)
approvals.register(
    app,
    ctx={
        "current_user": current_user,
        "staff_required": staff_required,
        "request_or_none": _request_or_none,
        "rebuild": rebuild_dsa,
    },
)
integrations.register(
    app,
    ctx={
        "current_user": current_user,
        "staff_required": staff_required,
        "apply_status_change": apply_status_change,
    },
)
i18n.register(
    app,
    ctx={
        "current_user": current_user,
        "login_required": login_required,
        "staff_required": staff_required,
    },
)
accounts.register(
    app,
    ctx={
        "current_user": current_user,
        "login_required": login_required,
        "staff_required": staff_required,
        "request_or_none": _request_or_none,
    },
)
casework.register(
    app,
    ctx={
        "current_user": current_user,
        "login_required": login_required,
        "staff_required": staff_required,
        "request_or_none": _request_or_none,
    },
)
if os.environ.get("VERCEL"):
    db.load_sample_dataset(str(Path(__file__).with_name("data") / "sample_requests_500.csv"))
    db.link_sample_to_student("student@guidance.edu")
rebuild_dsa()

if __name__ == "__main__":
    app.run(
        host=os.environ.get("GUIDANCE_HOST", "127.0.0.1"),
        port=int(os.environ.get("GUIDANCE_PORT", "5000")),
        debug=os.environ.get("GUIDANCE_DEBUG", "0") == "1",
    )
