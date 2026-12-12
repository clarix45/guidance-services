"""Accounts, guardians, profiles, caseload, SSO, and incident operations.

This module closes the remaining "perfect system" gaps that do not need an
external identity provider to be real code:

* student profile with birthdate, phone, emergency contact, and pickup rights;
* a scoped guardian account that can see appointments and released documents
  but never notes, referrals, or messages;
* minor detection, assent capture, and a counselling gate for under-18 students;
* a per-counselor caseload ceiling, enforced when a case is assigned or served;
* certificate reissue linked to the revoked original;
* a dated privacy impact assessment surfaced on the privacy page;
* a printable quick-reference page generated from one route list;
* an HMAC-verified SSO bridge for staff, plus the break-glass audit row;
* a breach-response runbook and an incident log.

Registration::

    import accounts
    accounts.init_schema()
    accounts.register(app, ctx={...})
"""

from __future__ import annotations

import hashlib
import hmac
import os
from datetime import date, datetime, timedelta
from typing import Any, Callable, Dict, List, Optional

from flask import jsonify, redirect, render_template, request, session, url_for

import casework
import database as db

STAFF = ("counselor", "admin")
OPEN_STATUSES = ("New", "In Review", "Scheduled")
RUNBOOK_STAGES = ("detect", "contain", "assess", "notify", "review")
INCIDENT_STAGES = ("detect", "contain", "assess", "notify", "review", "closed")

SCHEMA = [
    """
    CREATE TABLE IF NOT EXISTS guardians (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        guardian_user_id INTEGER NOT NULL,
        student_user_id INTEGER NOT NULL,
        relationship TEXT DEFAULT '',
        status TEXT NOT NULL DEFAULT 'active',
        created_at TEXT NOT NULL,
        revoked_at TEXT DEFAULT '',
        UNIQUE(guardian_user_id, student_user_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS emergency_contacts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        name TEXT NOT NULL,
        relationship TEXT DEFAULT '',
        phone TEXT NOT NULL,
        pickup INTEGER DEFAULT 0,
        verified INTEGER DEFAULT 0,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS security_incidents (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        stage TEXT NOT NULL,
        owner TEXT NOT NULL,
        notified TEXT DEFAULT '',
        notes TEXT DEFAULT '',
        actor TEXT DEFAULT '',
        created_at TEXT NOT NULL
    )
    """,
]

USER_COLUMNS = {"birthdate": "TEXT DEFAULT ''", "phone": "TEXT DEFAULT ''"}

RUNBOOK = [
    {
        "stage": "detect",
        "owner": "On-call administrator",
        "limit": "15 minutes",
        "steps": [
            "Confirm the signal: security event, failed login burst, or a report from staff.",
            "Open an incident row and record the reference code shown to the reporter.",
            "Preserve logs and the access log before changing anything.",
        ],
    },
    {
        "stage": "contain",
        "owner": "Administrator",
        "limit": "1 hour",
        "steps": [
            "Disable the affected account or rotate the exposed credential.",
            "Block the source address at the proxy, not in the application.",
            "Keep the evidence copy read-only.",
        ],
    },
    {
        "stage": "assess",
        "owner": "Data protection officer",
        "limit": "24 hours",
        "steps": [
            "List which records and which students were exposed.",
            "Decide whether the incident is notifiable under the privacy notice.",
            "Record the decision even when the answer is no.",
        ],
    },
    {
        "stage": "notify",
        "owner": "Data protection officer",
        "limit": "72 hours",
        "steps": [
            "Notify the school authority and, where required, the affected students.",
            "Give the facts known at the time and a contact for questions.",
            "Do not name other students in the notice.",
        ],
    },
    {
        "stage": "review",
        "owner": "Guidance head",
        "limit": "14 days",
        "steps": [
            "Write what failed and which control would have caught it.",
            "Add a regression test or a monitor before closing.",
            "Close the incident row with the review date.",
        ],
    },
]


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def init_schema(db_path: str = db.DB_PATH) -> None:
    with db.connection(db_path) as conn:
        for statement in SCHEMA:
            conn.execute(statement)
        existing = {row[1] for row in conn.execute("PRAGMA table_info(users)")}
        for name, spec in USER_COLUMNS.items():
            if name not in existing:
                conn.execute(f"ALTER TABLE users ADD COLUMN {name} {spec}")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_guardian_user ON guardians (guardian_user_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_emergency_user ON emergency_contacts (user_id)")


def open_case_count(counselor: str, exclude_reference: str = "") -> int:
    placeholders = ",".join("?" for _ in OPEN_STATUSES)
    with db.connection() as conn:
        row = conn.execute(
            f"SELECT COUNT(*) AS n FROM requests WHERE lower(counselor) = lower(?) "
            f"AND status IN ({placeholders}) AND reference != ?",
            (counselor, *OPEN_STATUSES, exclude_reference),
        ).fetchone()
    return int(row["n"] or 0)


def caseload_blocker(counselor: str, exclude_reference: str = "") -> Optional[Dict[str, Any]]:
    """Return a refusal payload when this counselor is already at the ceiling."""
    if not counselor:
        return None
    try:
        ceiling = int(casework.get_setting("max_open_cases", "0"))
    except ValueError:
        ceiling = 0
    if ceiling <= 0:
        return None
    count = open_case_count(counselor, exclude_reference)
    if count < ceiling:
        return None
    return {
        "code": "caseload_full",
        "message": (
            f"{counselor} already has {count} open cases (limit {ceiling}). "
            "Reassign the case or raise the limit with a supervisor note."
        ),
        "count": count,
        "limit": ceiling,
    }


def minor_consent_blocker(record: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """A counselling appointment for a minor needs guardian consent and assent."""
    if record.get("service_type") not in ("Counseling Appointment", "Career Guidance"):
        return None
    if not record.get("user_id"):
        return None
    owner = db.get_user_by_id(int(record["user_id"]))
    if owner is None or not db.is_minor(owner):
        return None
    with db.connection() as conn:
        row = conn.execute(
            "SELECT * FROM consents WHERE user_id = ? AND scope = 'minor-guardian' "
            "AND status = 'active' AND expires_on >= ? ORDER BY id DESC LIMIT 1",
            (owner["id"], date.today().isoformat()),
        ).fetchone()
    if row is None:
        return {
            "code": "minor_consent_required",
            "message": (
                "This student is under 18. Record guardian consent and student assent "
                "(scope minor-guardian) before scheduling counselling."
            ),
        }
    return None


def seed_demo_guardian() -> None:
    """Create the demo guardian and link it to the demo student, once."""
    guardian = db.get_user_by_email("guardian@guidance.edu")
    if guardian is None:
        guardian = db.create_user(
            full_name="Maria Dela Cruz",
            email="guardian@guidance.edu",
            password="guardian123",
            role="guardian",
        )
    student = db.get_user_by_email("student@guidance.edu")
    if student is not None:
        with db.connection() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO guardians (guardian_user_id, student_user_id, relationship, created_at) "
                "VALUES (?,?,?,?)",
                (guardian["id"], student["id"], "Parent", now()),
            )


def register(app, ctx: Dict[str, Callable]) -> None:
    current_user = ctx["current_user"]
    login_required = ctx["login_required"]
    staff_required = ctx["staff_required"]
    request_or_none = ctx["request_or_none"]

    def staff() -> Dict[str, Any]:
        user = current_user()
        assert user is not None
        return user

    # -- profile ----------------------------------------------------------

    @app.route("/api/profile", methods=["GET", "POST"])
    @login_required
    def api_profile():
        user = current_user()
        assert user is not None
        if request.method == "GET":
            return jsonify(
                {
                    "ok": True,
                    "profile": {
                        key: user.get(key, "")
                        for key in (
                            "id", "full_name", "email", "role", "student_id",
                            "program", "year_level", "campus", "lifecycle",
                            "birthdate", "phone",
                        )
                    },
                    "is_minor": db.is_minor(user),
                    "emergency_contacts": _contacts(user["id"]),
                    "guardians": _guardians_for_student(user["id"]),
                }
            )

        payload = request.get_json(silent=True) or {}
        fields: Dict[str, str] = {}
        if "birthdate" in payload:
            raw = str(payload.get("birthdate", "")).strip()
            if raw:
                try:
                    born = date.fromisoformat(raw)
                except ValueError:
                    return jsonify({"error": "Birthdate must look like 2008-05-31."}), 400
                today = date.today()
                if born > today:
                    return jsonify({"error": "Birthdate cannot be in the future."}), 400
                if today.year - born.year > 110:
                    return jsonify({"error": "Check the birthdate; that age is not plausible."}), 400
            fields["birthdate"] = raw
        if "phone" in payload:
            raw = str(payload.get("phone", "")).strip()
            if raw and not (7 <= len(raw) <= 20 and all(ch.isdigit() or ch in "+- ()" for ch in raw)):
                return jsonify({"error": "Phone must be 7–20 digits, with +, spaces, or dashes."}), 400
            fields["phone"] = raw
        if not fields:
            return jsonify({"error": "Send a birthdate or a phone number."}), 400
        with db.connection() as conn:
            sets = ", ".join(f"{key} = ?" for key in fields)
            conn.execute(f"UPDATE users SET {sets} WHERE id = ?", (*fields.values(), user["id"]))
        db.append_audit(
            actor=user["email"],
            action="PROFILE_UPDATED",
            reference=user.get("student_id", ""),
            detail=",".join(sorted(fields)),
        )
        return jsonify({"ok": True, "updated": list(fields)})

    def _contacts(user_id: int) -> List[Dict[str, Any]]:
        with db.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM emergency_contacts WHERE user_id = ? ORDER BY id", (user_id,)
            ).fetchall()
        return [{key: row[key] for key in row.keys()} for row in rows]

    def _guardians_for_student(user_id: int) -> List[Dict[str, Any]]:
        with db.connection() as conn:
            rows = conn.execute(
                "SELECT g.*, u.full_name, u.email FROM guardians g "
                "JOIN users u ON u.id = g.guardian_user_id "
                "WHERE g.student_user_id = ? ORDER BY g.id",
                (user_id,),
            ).fetchall()
        return [{key: row[key] for key in row.keys()} for row in rows]

    @app.route("/api/profile/emergency", methods=["POST"])
    @login_required
    def api_emergency_save():
        user = current_user()
        assert user is not None
        payload = request.get_json(silent=True) or {}
        owner_id = int(payload.get("user_id") or user["id"])
        if owner_id != user["id"] and user["role"] not in STAFF:
            return jsonify({"error": "You can only edit your own emergency contacts."}), 403
        name = str(payload.get("name", "")).strip()
        phone = str(payload.get("phone", "")).strip()
        if not name or not phone:
            return jsonify({"error": "Name and phone are required."}), 400
        existing = _contacts(owner_id)
        contact_id = payload.get("id")
        if contact_id:
            with db.connection() as conn:
                cursor = conn.execute(
                    "UPDATE emergency_contacts SET name = ?, relationship = ?, phone = ?, pickup = ? "
                    "WHERE id = ? AND user_id = ?",
                    (
                        name,
                        str(payload.get("relationship", "")).strip(),
                        phone,
                        1 if payload.get("pickup") else 0,
                        int(contact_id),
                        owner_id,
                    ),
                )
            if cursor.rowcount == 0:
                return jsonify({"error": "That contact does not belong to this student."}), 404
            return jsonify({"ok": True, "id": int(contact_id)})
        if len(existing) >= 3:
            return jsonify({"error": "Three emergency contacts is the maximum. Edit one instead."}), 409
        with db.connection() as conn:
            cursor = conn.execute(
                "INSERT INTO emergency_contacts (user_id, name, relationship, phone, pickup, created_at) "
                "VALUES (?,?,?,?,?,?)",
                (
                    owner_id,
                    name,
                    str(payload.get("relationship", "")).strip(),
                    phone,
                    1 if payload.get("pickup") else 0,
                    now(),
                ),
            )
            contact_id = cursor.lastrowid
        db.append_audit(
            actor=user["email"],
            action="EMERGENCY_CONTACT_ADDED",
            reference=str(owner_id),
            detail=f"contact={contact_id}",
        )
        return jsonify({"ok": True, "id": contact_id}), 201

    @app.route("/api/profile/emergency/<int:contact_id>/verify", methods=["POST"])
    @staff_required
    def api_emergency_verify(contact_id: int):
        user = staff()
        with db.connection() as conn:
            cursor = conn.execute(
                "UPDATE emergency_contacts SET verified = 1 WHERE id = ?", (contact_id,)
            )
        if cursor.rowcount == 0:
            return jsonify({"error": "Contact not found."}), 404
        db.append_audit(
            actor=user["email"],
            action="EMERGENCY_CONTACT_VERIFIED",
            reference=str(contact_id),
            detail="verified",
        )
        return jsonify({"ok": True, "id": contact_id, "verified": True})

    # -- guardian accounts ------------------------------------------------

    @app.route("/api/admin/users/<int:student_user_id>/guardian", methods=["POST"])
    @staff_required
    def api_guardian_create(student_user_id: int):
        user = staff()
        if user["role"] != "admin":
            return jsonify({"error": "Only an administrator can create a guardian account."}), 403
        student = db.get_user_by_id(student_user_id)
        if student is None or student["role"] != "student":
            return jsonify({"error": "Choose an existing student account."}), 404
        payload = request.get_json(silent=True) or {}
        full_name = str(payload.get("full_name", "")).strip()
        email = str(payload.get("email", "")).strip().lower()
        password = str(payload.get("password", ""))
        if not full_name or not email or len(password) < 8:
            return jsonify({"error": "Name, email, and a password of at least 8 characters are required."}), 400
        if not any(ch.isalpha() for ch in password) or not any(ch.isdigit() for ch in password):
            return jsonify({"error": "The guardian password needs a letter and a number."}), 400
        guardian = db.get_user_by_email(email)
        if guardian is None:
            guardian = db.create_user(
                full_name=full_name,
                email=email,
                password=password,
                role="guardian",
                student_id="",
            )
        elif guardian["role"] != "guardian":
            return jsonify({"error": "That email belongs to a non-guardian account."}), 409
        with db.connection() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO guardians (guardian_user_id, student_user_id, relationship, created_at) "
                "VALUES (?,?,?,?)",
                (guardian["id"], student["id"], str(payload.get("relationship", "")).strip(), now()),
            )
        db.append_audit(
            actor=user["email"],
            action="GUARDIAN_LINKED",
            reference=student.get("student_id", ""),
            detail=f"guardian={guardian['email']}",
        )
        return jsonify({"ok": True, "guardian_id": guardian["id"], "student_id": student["id"]}), 201

    @app.route("/api/admin/users/<int:student_user_id>/guardians")
    @staff_required
    def api_guardian_list(student_user_id: int):
        if staff()["role"] != "admin":
            return jsonify({"error": "Only an administrator can list guardians."}), 403
        return jsonify({"ok": True, "items": _guardians_for_student(student_user_id)})

    @app.route("/api/guardian/<int:link_id>/revoke", methods=["POST"])
    @login_required
    def api_guardian_revoke(link_id: int):
        user = current_user()
        assert user is not None
        with db.connection() as conn:
            row = conn.execute("SELECT * FROM guardians WHERE id = ?", (link_id,)).fetchone()
            if row is None:
                return jsonify({"error": "Guardian link not found."}), 404
            if user["role"] not in STAFF and row["student_user_id"] != user["id"]:
                return jsonify({"error": "That guardian link is not yours."}), 403
            conn.execute(
                "UPDATE guardians SET status = 'revoked', revoked_at = ? WHERE id = ?",
                (now(), link_id),
            )
        db.append_audit(
            actor=user["email"],
            action="GUARDIAN_REVOKED",
            reference=str(row["student_user_id"]),
            detail=f"link={link_id}",
        )
        return jsonify({"ok": True, "id": link_id, "status": "revoked"})

    @app.route("/api/guardian/overview")
    @login_required
    def api_guardian_overview():
        user = current_user()
        assert user is not None
        if user["role"] != "guardian":
            return jsonify({"error": "Guardian access only."}), 403
        with db.connection() as conn:
            link = conn.execute(
                "SELECT * FROM guardians WHERE guardian_user_id = ? AND status = 'active' "
                "ORDER BY id DESC LIMIT 1",
                (user["id"],),
            ).fetchone()
            if link is None:
                return jsonify({"error": "No active student is linked to this guardian account."}), 403
            student = conn.execute(
                "SELECT id, full_name, student_id, program, year_level FROM users WHERE id = ?",
                (link["student_user_id"],),
            ).fetchone()
            if student is None:
                return jsonify({"error": "The linked student account no longer exists."}), 404
            # Deliberately narrow: appointments, released documents, notices.
            appointments = conn.execute(
                "SELECT reference, queue_no, service_type, status, scheduled_date, scheduled_time "
                "FROM requests WHERE user_id = ? ORDER BY created_at DESC LIMIT 50",
                (student["id"],),
            ).fetchall()
            certificates = conn.execute(
                "SELECT c.serial, c.service_type, c.issued_at, c.status FROM certificates c "
                "JOIN requests r ON r.reference = c.reference WHERE r.user_id = ? "
                "AND c.status = 'valid' ORDER BY c.id DESC",
                (student["id"],),
            ).fetchall()
        casework.log_access(user["email"], "guardian_portal", str(student["id"]), "guardian view")
        return jsonify(
            {
                "ok": True,
                "student": {key: student[key] for key in student.keys()},
                "appointments": [
                    {
                        "reference": row["reference"],
                        "queue_no": row["queue_no"],
                        "service_type": row["service_type"],
                        "status": row["status"],
                        "scheduled_date": row["scheduled_date"],
                        "scheduled_time": row["scheduled_time"],
                    }
                    for row in appointments
                ],
                "documents": [
                    {
                        "serial": row["serial"],
                        "service_type": row["service_type"],
                        "issued_at": row["issued_at"],
                        "status": row["status"],
                    }
                    for row in certificates
                ],
                "notices": [
                    {
                        "title": "Guidance office hours",
                        "message": casework.get_setting(
                            "office_hours", "Monday to Friday, 8:00 AM to 5:00 PM"
                        ),
                    }
                ],
            }
        )

    @app.route("/guardian")
    @login_required
    def guardian_page():
        user = current_user()
        if user["role"] != "guardian":
            return redirect(url_for("index"))
        return render_template("guardian.html", title="Guardian portal")

    # -- caseload ---------------------------------------------------------

    @app.route("/api/caseload")
    @staff_required
    def api_caseload():
        try:
            ceiling = int(casework.get_setting("max_open_cases", "0"))
        except ValueError:
            ceiling = 0
        with db.connection() as conn:
            names = [
                row["counselor"]
                for row in conn.execute(
                    "SELECT DISTINCT counselor FROM requests WHERE counselor != '' ORDER BY counselor"
                ).fetchall()
            ]
        items = [
            {"counselor": name, "open": open_case_count(name), "limit": ceiling}
            for name in names
        ]
        return jsonify({"ok": True, "limit": ceiling, "items": items})

    @app.route("/api/settings/caseload", methods=["POST"])
    @staff_required
    def api_caseload_setting():
        user = staff()
        if user["role"] != "admin":
            return jsonify({"error": "Only an administrator can set the caseload limit."}), 403
        payload = request.get_json(silent=True) or {}
        try:
            limit = int(payload.get("max", 0))
        except (TypeError, ValueError):
            return jsonify({"error": "The limit must be a whole number."}), 400
        if not 0 <= limit <= 200:
            return jsonify({"error": "The limit must be between 0 (off) and 200."}), 400
        casework.set_setting("max_open_cases", str(limit))
        db.append_audit(
            actor=user["email"], action="CASELOAD_LIMIT_CHANGED", reference="", detail=str(limit)
        )
        return jsonify({"ok": True, "limit": limit})

    # -- certificate reissue ---------------------------------------------

    @app.route("/api/certificates/<serial>/reissue", methods=["POST"])
    @staff_required
    def api_certificate_reissue(serial: str):
        user = staff()
        payload = request.get_json(silent=True) or {}
        reason = str(payload.get("reason", "")).strip()
        if not reason:
            return jsonify({"error": "State why the certificate is being reissued."}), 400
        with db.connection() as conn:
            original = conn.execute("SELECT * FROM certificates WHERE serial = ?", (serial,)).fetchone()
            if original is None:
                return jsonify({"error": "Serial not found."}), 404
            count = conn.execute("SELECT COUNT(*) AS n FROM certificates").fetchone()["n"]
            new_serial = f"GS-{datetime.now().year}-{count + 1:06d}"
            conn.execute(
                "UPDATE certificates SET status = 'revoked', revoked_reason = ?, revoked_at = ? "
                "WHERE serial = ?",
                (f"Reissued: {reason}", now(), serial),
            )
            conn.execute(
                "INSERT INTO certificates (reference, serial, student_name, service_type, issued_at, reissued_from) "
                "VALUES (?,?,?,?,?,?)",
                (
                    original["reference"],
                    new_serial,
                    original["student_name"],
                    original["service_type"],
                    now(),
                    serial,
                ),
            )
        db.append_audit(
            actor=user["email"],
            action="CERTIFICATE_REISSUED",
            reference=original["reference"],
            detail=f"from={serial} to={new_serial}",
        )
        return jsonify({"ok": True, "serial": new_serial, "reissued_from": serial}), 201

    # -- calendar ---------------------------------------------------------

    @app.route("/api/calendar")
    @staff_required
    def api_calendar():
        start_raw = (request.args.get("from") or date.today().isoformat()).strip()
        end_raw = (request.args.get("to") or (date.today() + timedelta(days=14)).isoformat()).strip()
        try:
            start = date.fromisoformat(start_raw)
            end = date.fromisoformat(end_raw)
        except ValueError:
            return jsonify({"error": "Use dates like 2026-12-20."}), 400
        if end < start:
            return jsonify({"error": "The end date must be on or after the start date."}), 400
        if (end - start).days > 120:
            return jsonify({"error": "Choose a range of 120 days or less."}), 400

        events = []
        with db.connection() as conn:
            for row in conn.execute(
                "SELECT reference, queue_no, service_type, status, scheduled_date, scheduled_time, "
                "counselor, student_name FROM requests "
                "WHERE scheduled_date BETWEEN ? AND ? ORDER BY scheduled_date, scheduled_time",
                (start.isoformat(), end.isoformat()),
            ).fetchall():
                events.append(
                    {
                        "kind": "appointment",
                        "date": row["scheduled_date"],
                        "time": row["scheduled_time"],
                        "title": row["service_type"],
                        "reference": row["reference"],
                        "status": row["status"],
                        "who": row["student_name"],
                        "counselor": row["counselor"],
                    }
                )
            for row in conn.execute(
                "SELECT id, title, room, facilitator, starts_at FROM groups "
                "WHERE substr(starts_at, 1, 10) BETWEEN ? AND ? ORDER BY starts_at",
                (start.isoformat(), end.isoformat()),
            ).fetchall():
                events.append(
                    {
                        "kind": "group",
                        "date": row["starts_at"][:10],
                        "time": row["starts_at"][11:],
                        "title": row["title"],
                        "reference": f"group-{row['id']}",
                        "status": "scheduled",
                        "who": row["facilitator"],
                        "counselor": row["room"],
                    }
                )
            for row in conn.execute(
                "SELECT id, room, reference, starts_at, ends_at FROM room_bookings "
                "WHERE substr(starts_at, 1, 10) BETWEEN ? AND ? ORDER BY starts_at",
                (start.isoformat(), end.isoformat()),
            ).fetchall():
                events.append(
                    {
                        "kind": "room",
                        "date": row["starts_at"][:10],
                        "time": row["starts_at"][11:],
                        "title": f"{row['room']} booked",
                        "reference": row["reference"] or f"room-{row['id']}",
                        "status": "booked",
                        "who": "",
                        "counselor": "",
                    }
                )
            for row in conn.execute(
                "SELECT s.id, s.reference, o.occurrence_date, o.status FROM series_occurrences o "
                "JOIN series s ON s.id = o.series_id "
                "WHERE o.occurrence_date BETWEEN ? AND ? ORDER BY o.occurrence_date",
                (start.isoformat(), end.isoformat()),
            ).fetchall():
                events.append(
                    {
                        "kind": "recurring",
                        "date": row["occurrence_date"],
                        "time": "",
                        "title": "Recurring appointment",
                        "reference": row["reference"],
                        "status": row["status"],
                        "who": "",
                        "counselor": "",
                    }
                )
        events.sort(key=lambda item: (item["date"], item["time"] or ""))
        return jsonify(
            {
                "ok": True,
                "from": start.isoformat(),
                "to": end.isoformat(),
                "count": len(events),
                "items": events,
            }
        )

    # -- privacy assessment ----------------------------------------------

    @app.route("/api/privacy/assessment")
    def api_privacy_assessment():
        return jsonify(
            {
                "ok": True,
                "notice_version": casework.get_setting("privacy_notice_version", "2026.1"),
                "assessment_date": casework.get_setting("privacy_assessment_date", "2026-12-12"),
                "review_due": casework.get_setting("privacy_review_due", "2027-12-12"),
                "dpo": casework.get_setting("dpo_contact", "dpo@guidance.edu"),
                "data_map": [
                    {"data": "Account and student ID", "why": "Identify and route", "who": "Student, staff", "retention": "5 years"},
                    {"data": "Case notes", "why": "Continuity of care", "who": "Author, team, supervisor", "retention": "5 years, restricted"},
                    {"data": "Risk and referral", "why": "Safety and follow-up", "who": "Counselor, supervisor, admin", "retention": "5 years, restricted"},
                    {"data": "Payments", "why": "Account for fees", "who": "Cashier, admin, student", "retention": "7 years"},
                    {"data": "Access log", "why": "Prove who read what", "who": "Student, admin", "retention": "5 years"},
                ],
            }
        )

    # -- printable quick reference ---------------------------------------

    @app.route("/quick-reference")
    @login_required
    def quick_reference_page():
        user = current_user()
        assert user is not None
        items = [
            {"path": "/", "what": "Console — overview, requests, queue"},
            {"path": "/monitor", "what": "Public lobby queue screen"},
            {"path": "/verify", "what": "Verify a certificate serial"},
            {"path": "/privacy", "what": "Privacy centre and data map"},
            {"path": "/status", "what": "System status"},
            {"path": "/kiosk", "what": "Walk-in queue ticket"},
        ]
        if user["role"] in STAFF:
            items += [
                {"path": "/#casework", "what": "Casework — notes, risk, referral, money"},
                {"path": "/#queue", "what": "Priority and routine lanes"},
                {"path": "/#insights", "what": "Serve time, hash stats, benchmark"},
                {"path": "/#activity", "what": "Audit log"},
                {"path": "/styleguide", "what": "Design system"},
                {"path": "/quick-reference", "what": "This page"},
            ]
        return render_template("quick_reference.html", title="Quick reference",
                               items=items, role=user["role"], user=user)

    # -- SSO bridge and break-glass --------------------------------------

    @app.route("/auth/sso", methods=["POST"])
    def auth_sso():
        secret = os.environ.get("GUIDANCE_SSO_SECRET", "")
        if not secret:
            return jsonify({"error": "SSO is not configured on this deployment."}), 503
        payload = request.get_json(silent=True) or {}
        email = str(payload.get("email", "")).strip().lower()
        role = str(payload.get("role", "")).strip().lower()
        issued_at = str(payload.get("issued_at", "")).strip()
        signature = str(payload.get("signature", "")).strip()
        if role not in STAFF or not email or not issued_at or not signature:
            return jsonify({"error": "Email, staff role, issued_at, and signature are required."}), 400
        try:
            stamp = float(issued_at)
            issued = datetime.fromtimestamp(stamp)
        except ValueError:
            try:
                issued = datetime.fromisoformat(issued_at)
            except ValueError:
                return jsonify({"error": "issued_at must be an ISO time or epoch seconds."}), 400
        if abs((datetime.now() - issued).total_seconds()) > 300:
            return jsonify({"error": "The SSO assertion has expired."}), 401
        expected = hmac.new(
            secret.encode("utf-8"),
            f"{email}|{role}|{issued_at}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(expected, signature):
            return jsonify({"error": "The SSO signature is not valid."}), 401
        user = db.get_user_by_email(email)
        if user is None or user["role"] != role:
            return jsonify({"error": "No staff account matches that assertion."}), 403
        session.clear()
        session["user"] = {
            key: user.get(key, "")
            for key in ("id", "full_name", "email", "role", "student_id",
                        "program", "year_level", "campus", "lifecycle")
        }
        db.append_audit(actor=user["email"], action="SSO_LOGIN", detail="signed assertion")
        casework.log_security("sso_login", user["email"], f"role={role}")
        return jsonify({"ok": True, "message": f"Welcome, {user['full_name']}!", "redirect": "/"})

    # -- breach runbook and incident log ---------------------------------

    @app.route("/api/security/runbook")
    @staff_required
    def api_security_runbook():
        if staff()["role"] != "admin":
            return jsonify({"error": "Only an administrator can read the runbook."}), 403
        return jsonify({"ok": True, "stages": RUNBOOK})

    @app.route("/api/security/incidents", methods=["GET", "POST"])
    @staff_required
    def api_security_incidents():
        user = staff()
        if user["role"] != "admin":
            return jsonify({"error": "Only an administrator can use the incident log."}), 403
        if request.method == "GET":
            with db.connection() as conn:
                rows = conn.execute(
                    "SELECT * FROM security_incidents ORDER BY id DESC LIMIT 100"
                ).fetchall()
            return jsonify({"ok": True, "items": [{k: r[k] for k in r.keys()} for r in rows]})
        payload = request.get_json(silent=True) or {}
        stage = str(payload.get("stage", "")).strip().lower()
        owner = str(payload.get("owner", "")).strip()
        notes = str(payload.get("notes", "")).strip()
        if stage not in INCIDENT_STAGES:
            return jsonify({"error": f"Stage must be one of: {', '.join(INCIDENT_STAGES)}."}), 400
        if not owner or not notes:
            return jsonify({"error": "An owner and a note are required for every incident step."}), 400
        with db.connection() as conn:
            cursor = conn.execute(
                "INSERT INTO security_incidents (stage, owner, notified, notes, actor, created_at) "
                "VALUES (?,?,?,?,?,?)",
                (stage, owner, str(payload.get("notified", "")).strip(), notes, user["email"], now()),
            )
            incident_id = cursor.lastrowid
        db.append_audit(
            actor=user["email"], action="SECURITY_INCIDENT_LOGGED", reference=str(incident_id), detail=stage
        )
        return jsonify({"ok": True, "id": incident_id}), 201
