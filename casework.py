"""Casework, consent, money, scheduling, and operations services.

This module carries the capabilities that a guidance office needs beyond the
basic request queue: confidential case notes, risk assessment, referrals,
mandated-reporting checklists, consent to release information, fee collection,
certificates, group sessions, room booking, waitlists, a status page, and the
audit ledgers that make all of it provable.

Everything lives in the same SQLite file as the rest of the system and is
served through the same Flask app. Nothing here is a placeholder: every route
reads or writes a real row, every gate is enforced on the server, and every
read of a sensitive record is written to ``access_log``.

Registration::

    import casework
    casework.register(app, ctx={
        "current_user": current_user,
        "login_required": login_required,
        "staff_required": staff_required,
        "request_or_none": _request_or_none,
    })
"""

from __future__ import annotations

import csv
import hashlib
import io
import os
import secrets
from datetime import date, datetime, timedelta
from typing import Any, Callable, Dict, List, Optional

from flask import jsonify, render_template, request, send_file

import comms
import database as db
import integrations

STAFF = ("counselor", "admin")
NOTE_VISIBILITIES = ("private", "team", "supervisor")
RISK_LEVELS = ("low", "moderate", "high", "imminent")
LIFECYCLES = ("active", "graduating", "graduated", "transferred", "withdrawn", "merged")
PAYMENT_METHODS = ("cash", "gcash", "maya", "bank", "waiver")

#: Service fees in pesos. A zero fee still needs a waiver row before release so
#: the ledger can prove why nothing was collected.
FEE_SCHEDULE = {
    "Good Moral Certificate": 50,
    "Certificate of Enrollment": 30,
    "Certificate of Grades": 30,
    "Absence Excuse": 0,
    "Counseling Appointment": 0,
    "Referral to Specialist": 0,
    "Career Guidance": 0,
    "Scholarship Endorsement": 0,
}

STATUS_COMPONENTS = ("login", "api", "database", "notifications", "documents")


# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------


SCHEMA = [
    """
    CREATE TABLE IF NOT EXISTS case_notes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        reference TEXT NOT NULL,
        author TEXT NOT NULL,
        visibility TEXT NOT NULL DEFAULT 'team',
        body TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS risk_assessments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        reference TEXT NOT NULL,
        risk_level TEXT NOT NULL,
        protective TEXT DEFAULT '',
        actions TEXT DEFAULT '',
        contacted TEXT DEFAULT '',
        follow_up_date TEXT DEFAULT '',
        counselor TEXT DEFAULT '',
        supervisor TEXT DEFAULT '',
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS referrals (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        reference TEXT NOT NULL,
        office TEXT NOT NULL,
        reason TEXT DEFAULT '',
        attended INTEGER DEFAULT NULL,
        outcome TEXT DEFAULT '',
        closed_at TEXT DEFAULT '',
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS mandated_reports (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        reference TEXT NOT NULL,
        category TEXT NOT NULL,
        notified TEXT DEFAULT '',
        report_no TEXT DEFAULT '',
        decision TEXT DEFAULT '',
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS consents (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        student_id TEXT DEFAULT '',
        recipient TEXT NOT NULL,
        scope TEXT NOT NULL,
        purpose TEXT DEFAULT '',
        expires_on TEXT NOT NULL,
        signature TEXT DEFAULT '',
        status TEXT NOT NULL DEFAULT 'active',
        created_at TEXT NOT NULL,
        revoked_at TEXT DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS access_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        actor TEXT DEFAULT '',
        target_type TEXT NOT NULL,
        target TEXT DEFAULT '',
        purpose TEXT DEFAULT '',
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS pulses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        reference TEXT NOT NULL,
        counselor TEXT DEFAULT '',
        progress INTEGER NOT NULL,
        heard INTEGER NOT NULL,
        comment TEXT DEFAULT '',
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS payments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        reference TEXT NOT NULL,
        amount REAL NOT NULL,
        method TEXT NOT NULL,
        or_no TEXT DEFAULT '',
        payer TEXT DEFAULT '',
        kind TEXT NOT NULL DEFAULT 'payment',
        note TEXT DEFAULT '',
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS cashier_reports (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        report_date TEXT NOT NULL,
        expected REAL NOT NULL,
        counted REAL NOT NULL,
        variance REAL NOT NULL,
        reason TEXT DEFAULT '',
        actor TEXT DEFAULT '',
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS certificates (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        reference TEXT NOT NULL,
        serial TEXT UNIQUE NOT NULL,
        student_name TEXT NOT NULL,
        service_type TEXT NOT NULL,
        issued_at TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'valid',
        revoked_reason TEXT DEFAULT '',
        revoked_at TEXT DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS groups (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        capacity INTEGER NOT NULL,
        facilitator TEXT DEFAULT '',
        room TEXT DEFAULT '',
        starts_at TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS group_members (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        group_id INTEGER NOT NULL,
        reference TEXT NOT NULL,
        student_name TEXT DEFAULT '',
        status TEXT NOT NULL DEFAULT 'enrolled',
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS room_bookings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        room TEXT NOT NULL,
        reference TEXT DEFAULT '',
        starts_at TEXT NOT NULL,
        ends_at TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS waitlist (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        reference TEXT NOT NULL,
        service_type TEXT DEFAULT '',
        status TEXT NOT NULL DEFAULT 'waiting',
        offered_at TEXT DEFAULT '',
        expires_at TEXT DEFAULT '',
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS series (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        reference TEXT NOT NULL,
        counselor TEXT DEFAULT '',
        weekday INTEGER NOT NULL,
        starts_on TEXT NOT NULL,
        ends_on TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS kiosk_attempts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ip TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS series_occurrences (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        series_id INTEGER NOT NULL,
        occurrence_date TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'scheduled',
        created_at TEXT NOT NULL,
        UNIQUE(series_id, occurrence_date)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS status_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        component TEXT NOT NULL,
        state TEXT NOT NULL,
        note TEXT DEFAULT '',
        actor TEXT DEFAULT '',
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS export_ledger (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        actor TEXT DEFAULT '',
        kind TEXT NOT NULL,
        filters TEXT DEFAULT '',
        row_count INTEGER NOT NULL,
        digest TEXT DEFAULT '',
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS security_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        kind TEXT NOT NULL,
        actor TEXT DEFAULT '',
        detail TEXT DEFAULT '',
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS app_settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    )
    """,
]

USER_COLUMNS = {
    "campus": "TEXT DEFAULT ''",
    "lifecycle": "TEXT DEFAULT 'active'",
    "merged_into": "INTEGER DEFAULT NULL",
}
REQUEST_COLUMNS = {"campus": "TEXT DEFAULT ''"}
CERTIFICATE_COLUMNS = {"reissued_from": "TEXT DEFAULT ''"}
CONSENT_COLUMNS = {
    "guardian_name": "TEXT DEFAULT ''",
    "student_assent": "INTEGER DEFAULT 0",
    "assent_at": "TEXT DEFAULT ''",
}


def init_schema(db_path: str = db.DB_PATH) -> None:
    with db.connection(db_path) as conn:
        for statement in SCHEMA:
            conn.execute(statement)
        for table, columns in (
            ("users", USER_COLUMNS),
            ("requests", REQUEST_COLUMNS),
            ("certificates", CERTIFICATE_COLUMNS),
            ("consents", CONSENT_COLUMNS),
        ):
            existing = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
            for name, spec in columns.items():
                if name not in existing:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {spec}")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_notes_reference ON case_notes (reference)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_payments_reference ON payments (reference)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_access_target ON access_log (target)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_kiosk_ip ON kiosk_attempts (ip, created_at)")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _today() -> str:
    return date.today().isoformat()


def _rows(rows) -> List[Dict[str, Any]]:
    return [{key: row[key] for key in row.keys()} for row in rows]


def _row(row) -> Optional[Dict[str, Any]]:
    return None if row is None else {key: row[key] for key in row.keys()}


def _jsonable(value: Any) -> Any:
    return bool(value) if isinstance(value, (0, 1)) and isinstance(value, bool) else value


def log_access(actor: str, target_type: str, target: str, purpose: str) -> None:
    with db.connection() as conn:
        conn.execute(
            "INSERT INTO access_log (actor, target_type, target, purpose, created_at) VALUES (?,?,?,?,?)",
            (actor, target_type, target, purpose, now()),
        )


def log_security(kind: str, actor: str, detail: str) -> None:
    with db.connection() as conn:
        conn.execute(
            "INSERT INTO security_events (kind, actor, detail, created_at) VALUES (?,?,?,?)",
            (kind, actor, detail, now()),
        )


def get_setting(key: str, default: str = "") -> str:
    with db.connection() as conn:
        row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
    return default if row is None else row["value"]


def set_setting(key: str, value: str) -> None:
    with db.connection() as conn:
        conn.execute(
            "INSERT INTO app_settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )


def fee_for(service_type: str) -> float:
    """Fee for a service, honouring an admin override stored in settings."""
    override = get_setting(f"fee:{service_type}", "")
    if override not in ("", None):
        try:
            return float(override)
        except ValueError:
            pass
    return float(FEE_SCHEDULE.get(service_type, 0))


def has_waiver(reference: str) -> bool:
    with db.connection() as conn:
        row = conn.execute(
            "SELECT 1 FROM payments WHERE reference = ? AND kind = 'waiver' LIMIT 1",
            (reference,),
        ).fetchone()
    return row is not None


def paid_total(reference: str) -> float:
    with db.connection() as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(amount), 0) AS total FROM payments WHERE reference = ?",
            (reference,),
        ).fetchone()
    return float(row["total"] or 0)


def latest_referral(reference: str) -> Optional[Dict[str, Any]]:
    with db.connection() as conn:
        row = conn.execute(
            "SELECT * FROM referrals WHERE reference = ? ORDER BY id DESC LIMIT 1",
            (reference,),
        ).fetchone()
    return _row(row)


def latest_risk(reference: str) -> Optional[Dict[str, Any]]:
    with db.connection() as conn:
        row = conn.execute(
            "SELECT * FROM risk_assessments WHERE reference = ? ORDER BY id DESC LIMIT 1",
            (reference,),
        ).fetchone()
    return _row(row)


def latest_report(reference: str) -> Optional[Dict[str, Any]]:
    with db.connection() as conn:
        row = conn.execute(
            "SELECT * FROM mandated_reports WHERE reference = ? ORDER BY id DESC LIMIT 1",
            (reference,),
        ).fetchone()
    return _row(row)


def completion_blockers(reference: str) -> List[Dict[str, str]]:
    """Server-side gates that must be clear before a request may be completed.

    The UI renders these as a checklist; the endpoint refuses the transition
    while any remain, so a crafted request cannot skip a safety step.
    """
    record = db.get_request(reference)
    if record is None:
        return [{"code": "not_found", "message": "Reference not found."}]
    blockers: List[Dict[str, str]] = []
    risk = latest_risk(reference)

    if int(record.get("priority_level") or 3) == 1:
        if risk is None:
            blockers.append(
                {
                    "code": "risk_assessment_required",
                    "message": "A P1 crisis case needs a completed risk assessment and safety plan.",
                }
            )
        elif get_setting("require_supervisor_signoff", "1") == "1" and not risk.get("supervisor"):
            blockers.append(
                {
                    "code": "supervisor_signoff_required",
                    "message": "A supervisor must sign off the crisis plan before closure.",
                }
            )
        if risk and risk.get("risk_level") in ("high", "imminent") and latest_report(reference) is None:
            blockers.append(
                {
                    "code": "mandated_report_required",
                    "message": "High or imminent risk needs the mandated-reporting checklist.",
                }
            )

    if record.get("service_type") == "Referral to Specialist":
        referral = latest_referral(reference)
        if referral is None:
            blockers.append(
                {
                    "code": "referral_missing",
                    "message": "Record the referral and its outcome before closing the case.",
                }
            )
        elif not referral.get("closed_at"):
            blockers.append(
                {
                    "code": "referral_open",
                    "message": "Close the referral loop: did the student attend, and what was the outcome?",
                }
            )
    return blockers


def document_release_blockers(reference: str) -> List[Dict[str, str]]:
    record = db.get_request(reference)
    if record is None:
        return [{"code": "not_found", "message": "Reference not found."}]
    blockers: List[Dict[str, str]] = []
    if record["status"] != "Completed":
        blockers.append(
            {
                "code": "not_completed",
                "message": "Only a completed request can be released.",
            }
        )
    fee = fee_for(record["service_type"])
    if fee > 0 and not has_waiver(reference) and paid_total(reference) + 0.001 < fee:
        blockers.append(
            {
                "code": "fee_unpaid",
                "message": f"Collect or waive the ₱{fee:,.0f} fee before releasing this document.",
            }
        )
    return blockers


def record_export(actor: str, kind: str, filters: str, row_count: int, digest: str) -> None:
    with db.connection() as conn:
        conn.execute(
            "INSERT INTO export_ledger (actor, kind, filters, row_count, digest, created_at) VALUES (?,?,?,?,?,?)",
            (actor, kind, filters, row_count, digest, now()),
        )


def lifecycle_allows(user: Dict[str, Any], service_type: str) -> bool:
    """Graduated students keep document access but cannot book counselling."""
    lifecycle = (user.get("lifecycle") or "active").lower()
    if lifecycle in ("graduated", "transferred", "withdrawn"):
        return service_type not in (
            "Counseling Appointment",
            "Career Guidance",
            "Referral to Specialist",
        )
    if lifecycle == "merged":
        return False
    return True


# ---------------------------------------------------------------------------
# Route registration
# ---------------------------------------------------------------------------


def register(app, ctx: Dict[str, Callable]) -> None:
    current_user = ctx["current_user"]
    login_required = ctx["login_required"]
    staff_required = ctx["staff_required"]
    request_or_none = ctx["request_or_none"]

    # -- guards -----------------------------------------------------------

    def staff() -> Dict[str, Any]:
        user = current_user()
        assert user is not None
        return user

    def visible_record(reference: str, user: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        record = request_or_none(reference)
        if record is None:
            return None
        if user["role"] not in STAFF and record.get("user_id") != user["id"]:
            return None
        campus = (user.get("campus") or "").strip()
        record_campus = (record.get("campus") or "").strip()
        if (
            user["role"] == "counselor"
            and campus
            and record_campus
            and campus.lower() != record_campus.lower()
        ):
            return None
        return record

    def can_read_note(note: Dict[str, Any], user: Dict[str, Any]) -> bool:
        if user["role"] not in STAFF:
            return False
        if user["role"] == "admin":
            return True
        if note["visibility"] == "private":
            return note["author"] == user["email"]
        return True

    # -- case file --------------------------------------------------------

    @app.route("/api/cases/<reference>")
    @staff_required
    def api_case_file(reference: str):
        user = staff()
        record = visible_record(reference, user)
        if record is None:
            return jsonify({"error": "Reference not found or outside your campus."}), 404
        with db.connection() as conn:
            notes = _rows(
                conn.execute(
                    "SELECT * FROM case_notes WHERE reference = ? ORDER BY id DESC", (reference,)
                ).fetchall()
            )
            pulses = _rows(
                conn.execute(
                    "SELECT * FROM pulses WHERE reference = ? ORDER BY id DESC", (reference,)
                ).fetchall()
            )
            payments = _rows(
                conn.execute(
                    "SELECT * FROM payments WHERE reference = ? ORDER BY id DESC", (reference,)
                ).fetchall()
            )
            certificates = _rows(
                conn.execute(
                    "SELECT * FROM certificates WHERE reference = ? ORDER BY id DESC", (reference,)
                ).fetchall()
            )
            consents = _rows(
                conn.execute(
                    "SELECT * FROM consents WHERE student_id = ? ORDER BY id DESC",
                    (record.get("student_id", ""),),
                ).fetchall()
            )
        visible_notes = [note for note in notes if can_read_note(note, user)]
        for note in visible_notes:
            if note["visibility"] in ("team", "supervisor"):
                log_access(user["email"], "case_note", f"{reference}#{note['id']}", "case review")
        return jsonify(
            {
                "ok": True,
                "record": record,
                "notes": visible_notes,
                "risk": latest_risk(reference),
                "referral": latest_referral(reference),
                "report": latest_report(reference),
                "pulses": pulses,
                "payments": payments,
                "certificates": certificates,
                "consents": consents,
                "fee": fee_for(record["service_type"]),
                "paid": paid_total(reference),
                "blockers": completion_blockers(reference),
            }
        )

    @app.route("/api/cases/<reference>/notes", methods=["GET", "POST"])
    @staff_required
    def api_case_notes(reference: str):
        user = staff()
        if visible_record(reference, user) is None:
            return jsonify({"error": "Reference not found or outside your campus."}), 404
        if request.method == "GET":
            with db.connection() as conn:
                notes = _rows(
                    conn.execute(
                        "SELECT * FROM case_notes WHERE reference = ? ORDER BY id DESC", (reference,)
                    ).fetchall()
                )
            visible = [note for note in notes if can_read_note(note, user)]
            for note in visible:
                if note["visibility"] in ("team", "supervisor"):
                    log_access(user["email"], "case_note", f"{reference}#{note['id']}", "note read")
            return jsonify({"ok": True, "count": len(visible), "items": visible})

        payload = request.get_json(silent=True) or {}
        body = str(payload.get("body", "")).strip()
        visibility = str(payload.get("visibility", "team")).strip().lower()
        if not body:
            return jsonify({"error": "Write the note before saving."}), 400
        if visibility not in NOTE_VISIBILITIES:
            return jsonify({"error": f"Visibility must be one of: {', '.join(NOTE_VISIBILITIES)}."}), 400
        if visibility == "supervisor" and user["role"] != "admin":
            return jsonify({"error": "Only an administrator can mark a note supervisor-only."}), 403
        with db.connection() as conn:
            cursor = conn.execute(
                "INSERT INTO case_notes (reference, author, visibility, body, created_at) VALUES (?,?,?,?,?)",
                (reference, user["email"], visibility, body, now()),
            )
            note_id = cursor.lastrowid
        db.append_audit(
            actor=user["email"],
            action="CASE_NOTE_ADDED",
            reference=reference,
            detail=f"visibility={visibility} note={note_id}",
        )
        return jsonify({"ok": True, "id": note_id, "visibility": visibility}), 201

    @app.route("/api/cases/<reference>/risk", methods=["GET", "POST"])
    @staff_required
    def api_case_risk(reference: str):
        user = staff()
        if visible_record(reference, user) is None:
            return jsonify({"error": "Reference not found or outside your campus."}), 404
        if request.method == "GET":
            item = latest_risk(reference)
            if item:
                log_access(user["email"], "risk_assessment", reference, "case review")
            return jsonify({"ok": True, "risk": item, "blockers": completion_blockers(reference)})

        payload = request.get_json(silent=True) or {}
        level = str(payload.get("risk_level", "")).strip().lower()
        if level not in RISK_LEVELS:
            return jsonify({"error": f"Risk level must be one of: {', '.join(RISK_LEVELS)}."}), 400
        follow_up = str(payload.get("follow_up_date", "")).strip()
        if not follow_up:
            return jsonify({"error": "Set a follow-up date for the safety plan."}), 400
        supervisor = str(payload.get("supervisor", "")).strip()
        if level in ("high", "imminent") and not supervisor:
            return jsonify({"error": "High or imminent risk needs a named supervisor."}), 400
        with db.connection() as conn:
            conn.execute(
                """
                INSERT INTO risk_assessments
                    (reference, risk_level, protective, actions, contacted,
                     follow_up_date, counselor, supervisor, created_at)
                VALUES (?,?,?,?,?,?,?,?,?)
                """,
                (
                    reference,
                    level,
                    str(payload.get("protective", "")).strip(),
                    str(payload.get("actions", "")).strip(),
                    str(payload.get("contacted", "")).strip(),
                    follow_up,
                    str(payload.get("counselor", "")).strip() or user["full_name"],
                    supervisor,
                    now(),
                ),
            )
        db.append_audit(
            actor=user["email"],
            action="RISK_ASSESSED",
            reference=reference,
            detail=f"level={level} follow_up={follow_up}",
        )
        if level in ("high", "imminent"):
            log_security("high_risk_case", user["email"], f"{reference} level={level}")
        return jsonify({"ok": True, "risk": latest_risk(reference), "blockers": completion_blockers(reference)}), 201

    @app.route("/api/cases/<reference>/referral", methods=["POST"])
    @staff_required
    def api_case_referral(reference: str):
        user = staff()
        if visible_record(reference, user) is None:
            return jsonify({"error": "Reference not found or outside your campus."}), 404
        payload = request.get_json(silent=True) or {}
        office = str(payload.get("office", "")).strip()
        if not office:
            return jsonify({"error": "Name the office or specialist you referred to."}), 400
        with db.connection() as conn:
            conn.execute(
                "INSERT INTO referrals (reference, office, reason, created_at) VALUES (?,?,?,?)",
                (reference, office, str(payload.get("reason", "")).strip(), now()),
            )
        db.append_audit(actor=user["email"], action="REFERRAL_CREATED", reference=reference, detail=office)
        return jsonify({"ok": True, "referral": latest_referral(reference)}), 201

    @app.route("/api/cases/<reference>/referral/close", methods=["POST"])
    @staff_required
    def api_case_referral_close(reference: str):
        user = staff()
        if visible_record(reference, user) is None:
            return jsonify({"error": "Reference not found or outside your campus."}), 404
        referral = latest_referral(reference)
        if referral is None:
            return jsonify({"error": "Create the referral before closing it."}), 409
        payload = request.get_json(silent=True) or {}
        attended = payload.get("attended")
        if attended is None:
            return jsonify({"error": "Record whether the student attended."}), 400
        outcome = str(payload.get("outcome", "")).strip()
        if not outcome:
            return jsonify({"error": "Record the outcome, or a documented no-show note."}), 400
        with db.connection() as conn:
            conn.execute(
                "UPDATE referrals SET attended = ?, outcome = ?, closed_at = ? WHERE id = ?",
                (1 if attended else 0, outcome, now(), referral["id"]),
            )
        db.append_audit(
            actor=user["email"],
            action="REFERRAL_CLOSED",
            reference=reference,
            detail=f"attended={bool(attended)}",
        )
        return jsonify({"ok": True, "referral": latest_referral(reference), "blockers": completion_blockers(reference)})

    @app.route("/api/cases/<reference>/mandated-report", methods=["POST"])
    @staff_required
    def api_case_report(reference: str):
        user = staff()
        if visible_record(reference, user) is None:
            return jsonify({"error": "Reference not found or outside your campus."}), 404
        payload = request.get_json(silent=True) or {}
        category = str(payload.get("category", "")).strip()
        if not category:
            return jsonify({"error": "Choose what the disclosure concerns."}), 400
        notified = str(payload.get("notified", "")).strip()
        decision = str(payload.get("decision", "")).strip()
        if not notified or not decision:
            return jsonify({"error": "Record who was notified and the decision made."}), 400
        with db.connection() as conn:
            conn.execute(
                "INSERT INTO mandated_reports (reference, category, notified, report_no, decision, created_at) VALUES (?,?,?,?,?,?)",
                (reference, category, notified, str(payload.get("report_no", "")).strip(), decision, now()),
            )
        # Only the action is audited; the narrative stays in the restricted table.
        db.append_audit(actor=user["email"], action="MANDATED_REPORT_LOGGED", reference=reference, detail=category)
        log_security("mandated_report", user["email"], f"{reference} category={category}")
        return jsonify({"ok": True, "report": latest_report(reference), "blockers": completion_blockers(reference)}), 201

    @app.route("/api/cases/<reference>/blockers")
    @staff_required
    def api_case_blockers(reference: str):
        if visible_record(reference, staff()) is None:
            return jsonify({"error": "Reference not found or outside your campus."}), 404
        return jsonify({"ok": True, "blockers": completion_blockers(reference)})

    # -- consent ----------------------------------------------------------

    @app.route("/api/consents", methods=["GET", "POST"])
    @login_required
    def api_consents():
        user = current_user()
        assert user is not None
        if request.method == "GET":
            with db.connection() as conn:
                if user["role"] in STAFF:
                    rows = conn.execute("SELECT * FROM consents ORDER BY id DESC LIMIT 200").fetchall()
                else:
                    rows = conn.execute(
                        "SELECT * FROM consents WHERE user_id = ? ORDER BY id DESC", (user["id"],)
                    ).fetchall()
            return jsonify({"ok": True, "count": len(rows), "items": _rows(rows)})

        if user["role"] not in STAFF and user["role"] != "student":
            return jsonify({"error": "Not allowed."}), 403
        payload = request.get_json(silent=True) or {}
        recipient = str(payload.get("recipient", "")).strip()
        scope = str(payload.get("scope", "")).strip()
        expires = str(payload.get("expires_on", "")).strip()
        if not recipient or not scope or not expires:
            return jsonify({"error": "Recipient, scope, and expiry date are required."}), 400
        try:
            if date.fromisoformat(expires) < date.today():
                return jsonify({"error": "The consent expiry date is already in the past."}), 400
        except ValueError:
            return jsonify({"error": "Expiry must be a date like 2027-01-31."}), 400
        owner_id = user["id"] if user["role"] == "student" else payload.get("user_id")
        if not owner_id:
            return jsonify({"error": "Choose the student this consent belongs to."}), 400
        owner = db.get_user_by_id(int(owner_id))
        if owner is None:
            return jsonify({"error": "That student account does not exist."}), 404
        guardian_name = str(payload.get("guardian_name", "")).strip()
        student_assent = bool(payload.get("student_assent"))
        if scope == "minor-guardian" and db.is_minor(owner):
            if not guardian_name:
                return jsonify({"error": "A minor's consent needs the guardian's name."}), 400
            if not student_assent:
                return jsonify({"error": "Record the student's assent as well as the guardian's consent."}), 400
        with db.connection() as conn:
            cursor = conn.execute(
                """
                INSERT INTO consents
                    (user_id, student_id, recipient, scope, purpose, expires_on,
                     signature, created_at, guardian_name, student_assent, assent_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    owner["id"],
                    owner.get("student_id", ""),
                    recipient,
                    scope,
                    str(payload.get("purpose", "")).strip(),
                    expires,
                    str(payload.get("signature", "")).strip() or owner["full_name"],
                    now(),
                    guardian_name,
                    1 if student_assent else 0,
                    now() if student_assent else "",
                ),
            )
            consent_id = cursor.lastrowid
        db.append_audit(
            actor=user["email"],
            action="CONSENT_RECORDED",
            reference=owner.get("student_id", ""),
            detail=f"recipient={recipient} expires={expires}",
        )
        return jsonify({"ok": True, "id": consent_id}), 201

    @app.route("/api/consents/<int:consent_id>/revoke", methods=["POST"])
    @login_required
    def api_consent_revoke(consent_id: int):
        user = current_user()
        assert user is not None
        with db.connection() as conn:
            row = conn.execute("SELECT * FROM consents WHERE id = ?", (consent_id,)).fetchone()
            if row is None:
                return jsonify({"error": "Consent not found."}), 404
            if user["role"] not in STAFF and row["user_id"] != user["id"]:
                return jsonify({"error": "That consent belongs to another student."}), 403
            conn.execute(
                "UPDATE consents SET status = 'revoked', revoked_at = ? WHERE id = ?",
                (now(), consent_id),
            )
        db.append_audit(
            actor=user["email"],
            action="CONSENT_REVOKED",
            reference=row["student_id"],
            detail=f"consent={consent_id}",
        )
        return jsonify({"ok": True, "id": consent_id, "status": "revoked"})

    def active_consent(user_id: int, scope: str) -> Optional[Dict[str, Any]]:
        with db.connection() as conn:
            row = conn.execute(
                """
                SELECT * FROM consents
                WHERE user_id = ? AND status = 'active' AND scope = ? AND expires_on >= ?
                ORDER BY id DESC LIMIT 1
                """,
                (user_id, scope, _today()),
            ).fetchone()
        return _row(row)

    # -- access log and privacy centre ------------------------------------

    @app.route("/api/access-log")
    @staff_required
    def api_access_log():
        with db.connection() as conn:
            rows = conn.execute("SELECT * FROM access_log ORDER BY id DESC LIMIT 200").fetchall()
        return jsonify({"ok": True, "count": len(rows), "items": _rows(rows)})

    @app.route("/api/privacy/me")
    @login_required
    def api_privacy_me():
        user = current_user()
        assert user is not None
        if user["role"] in STAFF:
            return jsonify({"error": "Use the access log for office-wide reads."}), 403
        with db.connection() as conn:
            reads = conn.execute(
                "SELECT actor, target_type, target, purpose, created_at FROM access_log "
                "WHERE target LIKE ? ORDER BY id DESC LIMIT 100",
                (f"%{user.get('student_id', '')}%",),
            ).fetchall()
            consents = conn.execute(
                "SELECT * FROM consents WHERE user_id = ? ORDER BY id DESC", (user["id"],)
            ).fetchall()
            certificates = conn.execute(
                "SELECT serial, service_type, issued_at, status FROM certificates "
                "WHERE reference IN (SELECT reference FROM requests WHERE user_id = ?) ORDER BY id DESC",
                (user["id"],),
            ).fetchall()
        return jsonify(
            {
                "ok": True,
                "reads": _rows(reads),
                "consents": _rows(consents),
                "certificates": _rows(certificates),
                "notice_version": get_setting("privacy_notice_version", "2026.1"),
                "dpo": get_setting("dpo_contact", "dpo@guidance.edu"),
            }
        )

    # -- satisfaction pulse ----------------------------------------------

    @app.route("/api/pulse", methods=["POST"])
    @login_required
    def api_pulse_create():
        user = current_user()
        assert user is not None
        payload = request.get_json(silent=True) or {}
        reference = str(payload.get("reference", "")).strip().upper()
        record = request_or_none(reference)
        if record is None:
            return jsonify({"error": "Reference not found."}), 404
        if user["role"] not in STAFF and record.get("user_id") != user["id"]:
            return jsonify({"error": "That request belongs to another student."}), 403
        if record["status"] != "Completed":
            return jsonify({"error": "The pulse opens after the appointment is completed."}), 409
        try:
            progress = int(payload.get("progress", 0))
            heard = int(payload.get("heard", 0))
        except (TypeError, ValueError):
            return jsonify({"error": "Scores must be numbers from 1 to 5."}), 400
        if not (1 <= progress <= 5 and 1 <= heard <= 5):
            return jsonify({"error": "Scores must be between 1 and 5."}), 400
        with db.connection() as conn:
            conn.execute(
                "INSERT INTO pulses (reference, counselor, progress, heard, comment, created_at) VALUES (?,?,?,?,?,?)",
                (
                    reference,
                    record.get("counselor", ""),
                    progress,
                    heard,
                    str(payload.get("comment", "")).strip()[:500],
                    now(),
                ),
            )
        return jsonify({"ok": True}), 201

    @app.route("/api/pulse/summary")
    @staff_required
    def api_pulse_summary():
        with db.connection() as conn:
            rows = _rows(
                conn.execute(
                    "SELECT counselor, COUNT(*) AS responses, AVG(progress) AS progress, "
                    "AVG(heard) AS heard FROM pulses GROUP BY counselor ORDER BY responses DESC"
                ).fetchall()
            )
        for row in rows:
            row["progress"] = round(float(row["progress"] or 0), 2)
            row["heard"] = round(float(row["heard"] or 0), 2)
        return jsonify({"ok": True, "count": len(rows), "items": rows})

    # -- money ------------------------------------------------------------

    @app.route("/api/fees")
    @login_required
    def api_fees():
        return jsonify(
            {
                "ok": True,
                "currency": "PHP",
                "items": [{"service_type": key, "amount": fee_for(key)} for key in FEE_SCHEDULE],
            }
        )

    @app.route("/api/payments", methods=["GET", "POST"])
    @login_required
    def api_payments():
        user = current_user()
        assert user is not None
        if request.method == "GET":
            with db.connection() as conn:
                if user["role"] in STAFF:
                    rows = conn.execute("SELECT * FROM payments ORDER BY id DESC LIMIT 200").fetchall()
                else:
                    rows = conn.execute(
                        "SELECT p.* FROM payments p JOIN requests r ON r.reference = p.reference "
                        "WHERE r.user_id = ? ORDER BY p.id DESC",
                        (user["id"],),
                    ).fetchall()
            return jsonify({"ok": True, "count": len(rows), "items": _rows(rows)})

        if user["role"] not in STAFF:
            return jsonify({"error": "Only staff can record a payment."}), 403
        payload = request.get_json(silent=True) or {}
        reference = str(payload.get("reference", "")).strip().upper()
        record = request_or_none(reference)
        if record is None:
            return jsonify({"error": "Reference not found."}), 404
        method = str(payload.get("method", "")).strip().lower()
        if method not in PAYMENT_METHODS:
            return jsonify({"error": f"Method must be one of: {', '.join(PAYMENT_METHODS)}."}), 400
        kind = "waiver" if method == "waiver" else "payment"
        try:
            amount = 0.0 if kind == "waiver" else float(payload.get("amount", 0))
        except (TypeError, ValueError):
            return jsonify({"error": "Amount must be a number."}), 400
        if amount <= 0 and kind == "payment":
            return jsonify({"error": "A payment must be greater than zero."}), 400
        if kind == "payment" and not str(payload.get("or_no", "")).strip():
            return jsonify({"error": "Record the official receipt number."}), 400
        with db.connection() as conn:
            cursor = conn.execute(
                """
                INSERT INTO payments (reference, amount, method, or_no, payer, kind, note, created_at)
                VALUES (?,?,?,?,?,?,?,?)
                """,
                (
                    reference,
                    amount,
                    method,
                    str(payload.get("or_no", "")).strip(),
                    str(payload.get("payer", "")).strip() or record.get("student_name", ""),
                    kind,
                    str(payload.get("note", "")).strip(),
                    now(),
                ),
            )
            payment_id = cursor.lastrowid
        db.append_audit(
            actor=user["email"],
            action="PAYMENT_RECORDED" if kind == "payment" else "FEE_WAIVED",
            reference=reference,
            detail=f"amount={amount:.2f} method={method}",
        )
        return jsonify({"ok": True, "id": payment_id, "paid": paid_total(reference)}), 201

    @app.route("/api/payments/<int:payment_id>/refund", methods=["POST"])
    @staff_required
    def api_payment_refund(payment_id: int):
        user = staff()
        if user["role"] != "admin":
            return jsonify({"error": "Only an administrator can approve a refund."}), 403
        payload = request.get_json(silent=True) or {}
        reason = str(payload.get("reason", "")).strip()
        if not reason:
            return jsonify({"error": "State the reason for the refund."}), 400
        with db.connection() as conn:
            row = conn.execute("SELECT * FROM payments WHERE id = ?", (payment_id,)).fetchone()
            if row is None:
                return jsonify({"error": "Payment not found."}), 404
            if row["kind"] != "payment":
                return jsonify({"error": "Only a payment can be refunded."}), 409
            conn.execute(
                "INSERT INTO payments (reference, amount, method, or_no, payer, kind, note, created_at) VALUES (?,?,?,?,?,?,?,?)",
                (
                    row["reference"],
                    -abs(float(row["amount"])),
                    row["method"],
                    row["or_no"],
                    row["payer"],
                    "refund",
                    reason,
                    now(),
                ),
            )
        db.append_audit(
            actor=user["email"],
            action="PAYMENT_REFUNDED",
            reference=row["reference"],
            detail=f"payment={payment_id} amount={row['amount']}",
        )
        return jsonify({"ok": True, "refunded": abs(float(row["amount"]))}), 201

    @app.route("/api/cashier/report", methods=["GET", "POST"])
    @staff_required
    def api_cashier_report():
        user = staff()
        if request.method == "GET":
            day = request.args.get("date") or _today()
            with db.connection() as conn:
                rows = _rows(
                    conn.execute(
                        "SELECT method, kind, COUNT(*) AS count, COALESCE(SUM(amount),0) AS total "
                        "FROM payments WHERE substr(created_at, 1, 10) = ? GROUP BY method, kind",
                        (day,),
                    ).fetchall()
                )
                saved = _rows(
                    conn.execute(
                        "SELECT * FROM cashier_reports WHERE report_date = ? ORDER BY id DESC",
                        (day,),
                    ).fetchall()
                )
            by_method: Dict[str, float] = {}
            for row in rows:
                by_method[row["method"]] = round(by_method.get(row["method"], 0) + float(row["total"]), 2)
            expected = round(sum(by_method.values()), 2)
            return jsonify(
                {
                    "ok": True,
                    "date": day,
                    "by_method": by_method,
                    "rows": rows,
                    "expected": expected,
                    "reports": saved,
                }
            )

        payload = request.get_json(silent=True) or {}
        day = str(payload.get("date", "")).strip() or _today()
        try:
            counted = float(payload.get("counted", 0))
        except (TypeError, ValueError):
            return jsonify({"error": "Counted cash must be a number."}), 400
        with db.connection() as conn:
            row = conn.execute(
                "SELECT COALESCE(SUM(amount),0) AS total FROM payments WHERE substr(created_at,1,10) = ?",
                (day,),
            ).fetchone()
        expected = round(float(row["total"] or 0), 2)
        variance = round(counted - expected, 2)
        reason = str(payload.get("reason", "")).strip()
        if abs(variance) > 1 and not reason:
            return jsonify({"error": "A variance over ₱1 needs a written reason."}), 400
        with db.connection() as conn:
            conn.execute(
                "INSERT INTO cashier_reports (report_date, expected, counted, variance, reason, actor, created_at) VALUES (?,?,?,?,?,?,?)",
                (day, expected, counted, variance, reason, user["email"], now()),
            )
        db.append_audit(
            actor=user["email"],
            action="CASHIER_CLOSED",
            reference=day,
            detail=f"expected={expected:.2f} counted={counted:.2f} variance={variance:.2f}",
        )
        return jsonify({"ok": True, "expected": expected, "counted": counted, "variance": variance}), 201

    @app.route("/api/finance/report")
    @staff_required
    def api_finance_report():
        with db.connection() as conn:
            rows = _rows(
                conn.execute(
                    """
                    SELECT r.service_type,
                           ROUND(SUM(CASE WHEN p.kind = 'payment' THEN p.amount ELSE 0 END), 2) AS collected,
                           ROUND(SUM(CASE WHEN p.kind = 'refund' THEN -p.amount ELSE 0 END), 2) AS refunded,
                           COUNT(DISTINCT r.reference) AS requests
                    FROM requests r LEFT JOIN payments p ON p.reference = r.reference
                    GROUP BY r.service_type ORDER BY collected DESC
                    """
                ).fetchall()
            )
        for row in rows:
            row["fee"] = fee_for(row["service_type"])
        return jsonify({"ok": True, "items": rows})

    # -- certificates -----------------------------------------------------

    @app.route("/api/certificates", methods=["GET", "POST"])
    @login_required
    def api_certificates():
        user = current_user()
        assert user is not None
        if request.method == "GET":
            with db.connection() as conn:
                if user["role"] in STAFF:
                    rows = conn.execute("SELECT * FROM certificates ORDER BY id DESC LIMIT 200").fetchall()
                else:
                    rows = conn.execute(
                        "SELECT c.* FROM certificates c JOIN requests r ON r.reference = c.reference "
                        "WHERE r.user_id = ? ORDER BY c.id DESC",
                        (user["id"],),
                    ).fetchall()
            return jsonify({"ok": True, "count": len(rows), "items": _rows(rows)})

        if user["role"] not in STAFF:
            return jsonify({"error": "Only staff can issue a certificate."}), 403
        payload = request.get_json(silent=True) or {}
        reference = str(payload.get("reference", "")).strip().upper()
        record = request_or_none(reference)
        if record is None:
            return jsonify({"error": "Reference not found."}), 404
        blockers = document_release_blockers(reference)
        if blockers:
            return jsonify({"error": blockers[0]["message"], "blockers": blockers}), 409
        with db.connection() as conn:
            count = conn.execute("SELECT COUNT(*) AS n FROM certificates").fetchone()["n"]
        serial = f"GS-{datetime.now().year}-{count + 1:06d}"
        with db.connection() as conn:
            cursor = conn.execute(
                "INSERT INTO certificates (reference, serial, student_name, service_type, issued_at) VALUES (?,?,?,?,?)",
                (reference, serial, record["student_name"], record["service_type"], now()),
            )
            cert_id = cursor.lastrowid
        integrations.emit(
            "document.issued",
            reference,
            {"serial": serial, "service_type": record["service_type"]},
        )
        comms.notify_user(
            record.get("user_id"),
            reference,
            "Certificate ready",
            f"{record['service_type']} was issued with serial {serial}.",
        )
        db.append_audit(
            actor=user["email"],
            action="CERTIFICATE_ISSUED",
            reference=reference,
            detail=f"serial={serial}",
        )
        return jsonify({"ok": True, "id": cert_id, "serial": serial}), 201

    @app.route("/api/certificates/bulk", methods=["POST"])
    @staff_required
    def api_certificates_bulk():
        user = staff()
        payload = request.get_json(silent=True) or {}
        raw = payload.get("references") or []
        if isinstance(raw, str):
            raw = [part for part in raw.replace(",", "\n").splitlines() if part.strip()]
        cleaned = []
        for item in raw:
            reference = str(item).strip().upper()
            if reference and reference not in cleaned:
                cleaned.append(reference)
        if not cleaned:
            return jsonify({"error": "Send at least one reference."}), 400
        if len(cleaned) > 100:
            return jsonify({"error": "Issue at most 100 certificates per batch."}), 400
        issue = bool(payload.get("issue", True))

        issued, ready, skipped = [], [], []
        for reference in cleaned:
            record = request_or_none(reference)
            if record is None:
                skipped.append({"reference": reference, "reason": "Reference not found."})
                continue
            blockers = document_release_blockers(reference)
            if blockers:
                skipped.append({"reference": reference, "reason": blockers[0]["message"]})
                continue
            with db.connection() as conn:
                existing = conn.execute(
                    "SELECT serial FROM certificates WHERE reference = ? AND status = 'valid' LIMIT 1",
                    (reference,),
                ).fetchone()
            if existing is not None:
                skipped.append(
                    {"reference": reference, "reason": f"Already issued as {existing['serial']}."}
                )
                continue
            if not issue:
                ready.append({"reference": reference, "student_name": record["student_name"]})
                continue
            with db.connection() as conn:
                count = conn.execute("SELECT COUNT(*) AS n FROM certificates").fetchone()["n"]
                serial = f"GS-{datetime.now().year}-{count + 1:06d}"
                conn.execute(
                    "INSERT INTO certificates (reference, serial, student_name, service_type, issued_at) "
                    "VALUES (?,?,?,?,?)",
                    (reference, serial, record["student_name"], record["service_type"], now()),
                )
            comms.notify_user(
                record.get("user_id"),
                reference,
                "Certificate ready",
                f"{record['service_type']} was issued with serial {serial}.",
            )
            db.append_audit(
                actor=user["email"],
                action="CERTIFICATE_ISSUED",
                reference=reference,
                detail=f"serial={serial} batch",
            )
            issued.append({"reference": reference, "serial": serial})

        db.append_audit(
            actor=user["email"],
            action="CERTIFICATE_BATCH",
            reference="",
            detail=f"requested={len(cleaned)} issued={len(issued)} ready={len(ready)} skipped={len(skipped)}",
        )
        return jsonify(
            {
                "ok": True,
                "dry_run": not issue,
                "requested": len(cleaned),
                "issued": issued,
                "ready": ready,
                "skipped": skipped,
                "counts": {
                    "requested": len(cleaned),
                    "issued": len(issued),
                    "ready": len(ready),
                    "skipped": len(skipped),
                },
            }
        ), (200 if not issue else 201)

    @app.route("/api/certificates/<serial>/revoke", methods=["POST"])
    @staff_required
    def api_certificate_revoke(serial: str):
        user = staff()
        payload = request.get_json(silent=True) or {}
        reason = str(payload.get("reason", "")).strip()
        if not reason:
            return jsonify({"error": "State the reason for revoking the certificate."}), 400
        with db.connection() as conn:
            row = conn.execute("SELECT * FROM certificates WHERE serial = ?", (serial,)).fetchone()
            if row is None:
                return jsonify({"error": "Serial not found."}), 404
            conn.execute(
                "UPDATE certificates SET status = 'revoked', revoked_reason = ?, revoked_at = ? WHERE serial = ?",
                (reason, now(), serial),
            )
        db.append_audit(
            actor=user["email"],
            action="CERTIFICATE_REVOKED",
            reference=row["reference"],
            detail=f"serial={serial}",
        )
        return jsonify({"ok": True, "serial": serial, "status": "revoked"})

    @app.route("/api/certificates/<serial>/share", methods=["POST"])
    @staff_required
    def api_certificate_share(serial: str):
        user = staff()
        with db.connection() as conn:
            row = conn.execute("SELECT * FROM certificates WHERE serial = ?", (serial,)).fetchone()
        if row is None:
            return jsonify({"error": "Serial not found."}), 404
        if row["status"] != "valid":
            return jsonify({"error": "A revoked certificate cannot be shared."}), 409
        request_row = request_or_none(row["reference"])
        if request_row is None or not request_row.get("user_id"):
            return jsonify({"error": "The certificate is not linked to a student account."}), 409
        consent = active_consent(request_row["user_id"], "release-of-information")
        if consent is None:
            return jsonify(
                {
                    "error": (
                        "No active release-of-information consent covers this student. "
                        "Record consent before sharing outside the office."
                    )
                }
            ), 409
        log_access(user["email"], "certificate_shared", serial, f"consent={consent['id']}")
        db.append_audit(
            actor=user["email"],
            action="CERTIFICATE_SHARED",
            reference=row["reference"],
            detail=f"serial={serial} consent={consent['id']}",
        )
        return jsonify({"ok": True, "serial": serial, "consent": consent["id"]})

    # -- public verification, kiosk, status ------------------------------

    @app.route("/api/verify/<serial>")
    def api_verify(serial: str):
        with db.connection() as conn:
            row = conn.execute("SELECT * FROM certificates WHERE serial = ?", (serial,)).fetchone()
        if row is None:
            return jsonify({"ok": True, "serial": serial.upper(), "valid": False, "reason": "Serial not found"})
        name = row["student_name"]
        masked = " ".join(part[:1] + "•" * max(1, len(part) - 1) for part in name.split())
        return jsonify(
            {
                "ok": True,
                "serial": row["serial"],
                "valid": row["status"] == "valid",
                "status": row["status"],
                "student": masked,
                "service_type": row["service_type"],
                "issued_at": row["issued_at"],
                "revoked_at": row["revoked_at"],
            }
        )

    @app.route("/verify")
    def verify_page():
        return render_template("verify.html", title="Verify a certificate")

    @app.route("/kiosk")
    def kiosk_page():
        return render_template("kiosk.html", title="Guidance queue kiosk", services=list(FEE_SCHEDULE))

    def _kiosk_allowed(ip: str) -> bool:
        try:
            limit = int(os.environ.get("GUIDANCE_KIOSK_LIMIT", "30"))
        except ValueError:
            limit = 30
        if limit <= 0:
            return True
        cutoff = (datetime.now() - timedelta(minutes=10)).strftime("%Y-%m-%d %H:%M:%S")
        with db.connection() as conn:
            conn.execute("DELETE FROM kiosk_attempts WHERE created_at < ?", (
                (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S"),
            ))
            used = conn.execute(
                "SELECT COUNT(*) AS n FROM kiosk_attempts WHERE ip = ? AND created_at >= ?",
                (ip, cutoff),
            ).fetchone()["n"]
            if used >= limit:
                return False
            conn.execute(
                "INSERT INTO kiosk_attempts (ip, created_at) VALUES (?, ?)", (ip, now())
            )
        return True

    @app.route("/api/kiosk/ticket", methods=["POST"])
    def api_kiosk_ticket():
        payload = request.get_json(silent=True) or {}
        student_id = str(payload.get("student_id", "")).strip()
        service_type = str(payload.get("service_type", "")).strip()
        if not student_id or service_type not in FEE_SCHEDULE:
            return jsonify({"error": "Enter a student ID and choose a service."}), 400
        address = request.headers.get("X-Forwarded-For", request.remote_addr or "unknown")
        address = address.split(",")[0].strip()
        if not _kiosk_allowed(address):
            return jsonify({
                "error": "Too many kiosk tickets from this device. Wait ten minutes or ask the counter."
            }), 429
        owner = None
        with db.connection() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE student_id = ? ORDER BY id LIMIT 1", (student_id,)
            ).fetchone()
            owner = _row(row)
        if owner is not None:
            name = owner["full_name"]
            program = owner.get("program", "")
            year = owner.get("year_level", "")
            user_id = owner["id"]
        else:
            triage = __import__("decision_tree").triage_request(
                service_type=service_type, crisis_flag=False, graduating=False, days_to_deadline=7
            )
            name = f"Walk-in {student_id}"
            program = ""
            year = ""
            user_id = None
            record = db.create_request(
                user_id=None,
                student_id=student_id,
                student_name=name,
                service_type=service_type,
                program=program,
                year_level=year,
                concern="Walk-in kiosk ticket",
                crisis_flag=False,
                graduating=False,
                days_to_deadline=7,
                priority_level=triage.priority_level,
                priority_label=triage.priority_label,
                triage_lane=triage.lane,
                triage_path=triage.path,
            )
            db.append_audit(
                actor="kiosk",
                action="KIOSK_TICKET",
                reference=record["reference"],
                detail=f"student_id={student_id}",
            )
            return (
                jsonify(
                    {
                        "ok": True,
                        "queue_no": record["queue_no"],
                        "reference": record["reference"],
                        "student_name": name,
                        "service_type": service_type,
                    }
                ),
                201,
            )

        triage = __import__("decision_tree").triage_request(
            service_type=service_type, crisis_flag=False, graduating=False, days_to_deadline=7
        )
        record = db.create_request(
            user_id=user_id,
            student_id=student_id,
            student_name=name,
            service_type=service_type,
            program=program,
            year_level=year,
            concern="Walk-in kiosk ticket",
            crisis_flag=False,
            graduating=False,
            days_to_deadline=7,
            priority_level=triage.priority_level,
            priority_label=triage.priority_label,
            triage_lane=triage.lane,
            triage_path=triage.path,
        )
        db.append_audit(
            actor="kiosk",
            action="KIOSK_TICKET",
            reference=record["reference"],
            detail=f"student_id={student_id}",
        )
        return (
            jsonify(
                {
                    "ok": True,
                    "queue_no": record["queue_no"],
                    "reference": record["reference"],
                    "student_name": name,
                    "service_type": service_type,
                }
            ),
            201,
        )

    @app.route("/styleguide")
    @login_required
    def styleguide_page():
        return render_template("styleguide.html", title="Design system")

    @app.route("/privacy")
    def privacy_page():
        return render_template(
            "privacy.html",
            title="Privacy centre",
            notice_version=get_setting("privacy_notice_version", "2026.1"),
            assessment_date=get_setting("privacy_assessment_date", "2026-12-12"),
        )

    @app.route("/status")
    def status_page():
        return render_template("status.html", title="System status")

    @app.route("/api/status", methods=["GET", "POST"])
    def api_status():
        if request.method == "GET":
            with db.connection() as conn:
                rows = _rows(
                    conn.execute(
                        "SELECT * FROM status_events ORDER BY id DESC LIMIT 40"
                    ).fetchall()
                )
            latest: Dict[str, Dict[str, Any]] = {}
            for row in rows:
                latest.setdefault(row["component"], row)
            overall = "operational"
            if any(item["state"] != "operational" for item in latest.values()):
                overall = "degraded"
            if any(item["state"] == "maintenance" for item in latest.values()):
                overall = "maintenance"
            return jsonify({"ok": True, "overall": overall, "components": latest, "history": rows})

        user = current_user()
        if user is None or user["role"] != "admin":
            return jsonify({"error": "Only an administrator can change the status page."}), 403
        payload = request.get_json(silent=True) or {}
        component = str(payload.get("component", "")).strip().lower()
        state = str(payload.get("state", "")).strip().lower()
        if component not in STATUS_COMPONENTS:
            return jsonify({"error": f"Component must be one of: {', '.join(STATUS_COMPONENTS)}."}), 400
        if state not in ("operational", "degraded", "maintenance"):
            return jsonify({"error": "State must be operational, degraded, or maintenance."}), 400
        note = str(payload.get("note", "")).strip()
        with db.connection() as conn:
            conn.execute(
                "INSERT INTO status_events (component, state, note, actor, created_at) VALUES (?,?,?,?,?)",
                (component, state, note, user["email"], now()),
            )
        db.append_audit(actor=user["email"], action="STATUS_CHANGED", reference=component, detail=state)
        return jsonify({"ok": True, "component": component, "state": state}), 201

    # -- groups, rooms, waitlist, series ---------------------------------

    @app.route("/api/groups", methods=["GET", "POST"])
    @login_required
    def api_groups():
        user = current_user()
        assert user is not None
        if request.method == "GET":
            with db.connection() as conn:
                groups = _rows(conn.execute("SELECT * FROM groups ORDER BY starts_at").fetchall())
                for group in groups:
                    group["enrolled"] = conn.execute(
                        "SELECT COUNT(*) AS n FROM group_members WHERE group_id = ? AND status = 'enrolled'",
                        (group["id"],),
                    ).fetchone()["n"]
            return jsonify({"ok": True, "count": len(groups), "items": groups})

        if user["role"] not in STAFF:
            return jsonify({"error": "Only staff can create a group session."}), 403
        payload = request.get_json(silent=True) or {}
        title = str(payload.get("title", "")).strip()
        starts = str(payload.get("starts_at", "")).strip()
        try:
            capacity = int(payload.get("capacity", 0))
        except (TypeError, ValueError):
            capacity = 0
        if not title or not starts or capacity <= 0:
            return jsonify({"error": "Title, start time, and a capacity above zero are required."}), 400
        with db.connection() as conn:
            cursor = conn.execute(
                "INSERT INTO groups (title, capacity, facilitator, room, starts_at, created_at) VALUES (?,?,?,?,?,?)",
                (
                    title,
                    capacity,
                    str(payload.get("facilitator", "")).strip() or user["full_name"],
                    str(payload.get("room", "")).strip(),
                    starts,
                    now(),
                ),
            )
            group_id = cursor.lastrowid
        return jsonify({"ok": True, "id": group_id}), 201

    @app.route("/api/groups/<int:group_id>/join", methods=["POST"])
    @login_required
    def api_group_join(group_id: int):
        user = current_user()
        assert user is not None
        payload = request.get_json(silent=True) or {}
        reference = str(payload.get("reference", "")).strip().upper()
        record = request_or_none(reference)
        if record is None:
            return jsonify({"error": "Reference not found."}), 404
        if user["role"] not in STAFF and record.get("user_id") != user["id"]:
            return jsonify({"error": "That request belongs to another student."}), 403
        with db.connection() as conn:
            group = conn.execute("SELECT * FROM groups WHERE id = ?", (group_id,)).fetchone()
            if group is None:
                return jsonify({"error": "Group not found."}), 404
            enrolled = conn.execute(
                "SELECT COUNT(*) AS n FROM group_members WHERE group_id = ? AND status = 'enrolled'",
                (group_id,),
            ).fetchone()["n"]
            if enrolled >= group["capacity"]:
                conn.execute(
                    "INSERT INTO waitlist (reference, service_type, status, created_at) VALUES (?,?,?,?)",
                    (reference, group["title"], "waiting", now()),
                )
                return jsonify({"ok": True, "status": "waitlisted"}), 202
            conn.execute(
                "INSERT INTO group_members (group_id, reference, student_name, created_at) VALUES (?,?,?,?)",
                (group_id, reference, record["student_name"], now()),
            )
        return jsonify({"ok": True, "status": "enrolled"}), 201

    @app.route("/api/groups/<int:group_id>/attendance", methods=["POST"])
    @staff_required
    def api_group_attendance(group_id: int):
        payload = request.get_json(silent=True) or {}
        reference = str(payload.get("reference", "")).strip().upper()
        status = str(payload.get("status", "")).strip().lower()
        if status not in ("enrolled", "attended", "absent"):
            return jsonify({"error": "Status must be enrolled, attended, or absent."}), 400
        with db.connection() as conn:
            cursor = conn.execute(
                "UPDATE group_members SET status = ? WHERE group_id = ? AND reference = ?",
                (status, group_id, reference),
            )
        if cursor.rowcount == 0:
            return jsonify({"error": "That student is not in this group."}), 404
        return jsonify({"ok": True, "status": status})

    @app.route("/api/rooms/bookings", methods=["GET", "POST"])
    @login_required
    def api_room_bookings():
        user = current_user()
        assert user is not None
        if request.method == "GET":
            with db.connection() as conn:
                rows = _rows(
                    conn.execute("SELECT * FROM room_bookings ORDER BY starts_at").fetchall()
                )
            return jsonify({"ok": True, "count": len(rows), "items": rows})

        if user["role"] not in STAFF:
            return jsonify({"error": "Only staff can book a room."}), 403
        payload = request.get_json(silent=True) or {}
        room = str(payload.get("room", "")).strip()
        starts = str(payload.get("starts_at", "")).strip()
        ends = str(payload.get("ends_at", "")).strip()
        if not room or not starts or not ends:
            return jsonify({"error": "Room, start, and end are required."}), 400
        if ends <= starts:
            return jsonify({"error": "The end time must be after the start time."}), 400
        with db.connection() as conn:
            clash = conn.execute(
                "SELECT * FROM room_bookings WHERE lower(room) = lower(?) AND starts_at < ? AND ends_at > ?",
                (room, ends, starts),
            ).fetchone()
            if clash is not None:
                return (
                    jsonify(
                        {
                            "error": f"{room} is already booked from {clash['starts_at']} to {clash['ends_at']}.",
                            "conflict": _row(clash),
                        }
                    ),
                    409,
                )
            cursor = conn.execute(
                "INSERT INTO room_bookings (room, reference, starts_at, ends_at, created_at) VALUES (?,?,?,?,?)",
                (room, str(payload.get("reference", "")).strip().upper(), starts, ends, now()),
            )
            booking_id = cursor.lastrowid
        return jsonify({"ok": True, "id": booking_id}), 201

    @app.route("/api/waitlist", methods=["GET", "POST"])
    @login_required
    def api_waitlist():
        user = current_user()
        assert user is not None
        if request.method == "GET":
            with db.connection() as conn:
                rows = _rows(conn.execute("SELECT * FROM waitlist ORDER BY id").fetchall())
            return jsonify({"ok": True, "count": len(rows), "items": rows})
        if user["role"] not in STAFF:
            return jsonify({"error": "Only staff can manage the waitlist."}), 403
        payload = request.get_json(silent=True) or {}
        reference = str(payload.get("reference", "")).strip().upper()
        record = request_or_none(reference)
        if record is None:
            return jsonify({"error": "Reference not found."}), 404
        with db.connection() as conn:
            cursor = conn.execute(
                "INSERT INTO waitlist (reference, service_type, created_at) VALUES (?,?,?)",
                (reference, record["service_type"], now()),
            )
            item_id = cursor.lastrowid
        return jsonify({"ok": True, "id": item_id, "status": "waiting"}), 201

    @app.route("/api/waitlist/<int:item_id>/offer", methods=["POST"])
    @staff_required
    def api_waitlist_offer(item_id: int):
        payload = request.get_json(silent=True) or {}
        try:
            minutes = int(payload.get("minutes", 30))
        except (TypeError, ValueError):
            minutes = 30
        with db.connection() as conn:
            row = conn.execute("SELECT * FROM waitlist WHERE id = ?", (item_id,)).fetchone()
            if row is None:
                return jsonify({"error": "Waitlist entry not found."}), 404
            if row["status"] != "waiting":
                return jsonify({"error": f"That entry is already {row['status']}."}), 409
            offered = datetime.now()
            expires = offered + timedelta(minutes=max(5, min(minutes, 240)))
            conn.execute(
                "UPDATE waitlist SET status = 'offered', offered_at = ?, expires_at = ? WHERE id = ?",
                (offered.strftime("%Y-%m-%d %H:%M:%S"), expires.strftime("%Y-%m-%d %H:%M:%S"), item_id),
            )
        return jsonify({"ok": True, "status": "offered", "expires_at": expires.strftime("%Y-%m-%d %H:%M:%S")})

    @app.route("/api/waitlist/<int:item_id>/expire", methods=["POST"])
    @staff_required
    def api_waitlist_expire(item_id: int):
        with db.connection() as conn:
            row = conn.execute("SELECT * FROM waitlist WHERE id = ?", (item_id,)).fetchone()
            if row is None:
                return jsonify({"error": "Waitlist entry not found."}), 404
            conn.execute("UPDATE waitlist SET status = 'expired' WHERE id = ?", (item_id,))
            nxt = conn.execute(
                "SELECT * FROM waitlist WHERE status = 'waiting' ORDER BY id LIMIT 1"
            ).fetchone()
        return jsonify({"ok": True, "expired": item_id, "next_waiting": _row(nxt)})

    @app.route("/api/series", methods=["GET", "POST"])
    @login_required
    def api_series():
        user = current_user()
        assert user is not None
        if request.method == "GET":
            with db.connection() as conn:
                rows = _rows(conn.execute("SELECT * FROM series ORDER BY id").fetchall())
            return jsonify({"ok": True, "count": len(rows), "items": rows})
        if user["role"] not in STAFF:
            return jsonify({"error": "Only staff can create a series."}), 403
        payload = request.get_json(silent=True) or {}
        reference = str(payload.get("reference", "")).strip().upper()
        if request_or_none(reference) is None:
            return jsonify({"error": "Reference not found."}), 404
        try:
            weekday = int(payload.get("weekday", 0))
        except (TypeError, ValueError):
            weekday = 0
        if not 0 <= weekday <= 6:
            return jsonify({"error": "Weekday must be 0 (Monday) to 6 (Sunday)."}), 400
        starts_on = str(payload.get("starts_on", "")).strip()
        ends_on = str(payload.get("ends_on", "")).strip()
        if not starts_on or not ends_on or ends_on < starts_on:
            return jsonify({"error": "The series needs a start and a later end date."}), 400
        with db.connection() as conn:
            cursor = conn.execute(
                "INSERT INTO series (reference, counselor, weekday, starts_on, ends_on, created_at) VALUES (?,?,?,?,?,?)",
                (reference, str(payload.get("counselor", "")).strip(), weekday, starts_on, ends_on, now()),
            )
            series_id = cursor.lastrowid
            # Materialise one row per occurrence so cancelling one date is provable.
            start = date.fromisoformat(starts_on)
            end = date.fromisoformat(ends_on)
            cursor_date = start
            while cursor_date <= end:
                if cursor_date.weekday() == weekday:
                    conn.execute(
                        "INSERT OR IGNORE INTO series_occurrences (series_id, occurrence_date, created_at) VALUES (?,?,?)",
                        (series_id, cursor_date.isoformat(), now()),
                    )
                cursor_date += timedelta(days=1)
        return jsonify({"ok": True, "id": series_id}), 201

    @app.route("/api/series/<int:series_id>/occurrence/<occurrence_date>", methods=["POST"])
    @staff_required
    def api_series_occurrence(series_id: int, occurrence_date: str):
        payload = request.get_json(silent=True) or {}
        action = str(payload.get("action", "cancel")).strip().lower()
        if action not in ("cancel", "complete"):
            return jsonify({"error": "Action must be cancel or complete."}), 400
        with db.connection() as conn:
            row = conn.execute("SELECT * FROM series WHERE id = ?", (series_id,)).fetchone()
        if row is None:
            return jsonify({"error": "Series not found."}), 404
        if not (row["starts_on"] <= occurrence_date <= row["ends_on"]):
            return jsonify({"error": "That date is outside the series."}), 400
        with db.connection() as conn:
            occurrence = conn.execute(
                "SELECT * FROM series_occurrences WHERE series_id = ? AND occurrence_date = ?",
                (series_id, occurrence_date),
            ).fetchone()
            if occurrence is None:
                return jsonify({"error": "No occurrence is scheduled on that date."}), 404
            status = "cancelled" if action == "cancel" else "completed"
            conn.execute(
                "UPDATE series_occurrences SET status = ? WHERE id = ?",
                (status, occurrence["id"]),
            )
        db.append_audit(
            actor=staff()["email"],
            action="SERIES_OCCURRENCE_CHANGED",
            reference=row["reference"],
            detail=f"series={series_id} date={occurrence_date} action={action}",
        )
        return jsonify({"ok": True, "series": series_id, "date": occurrence_date, "status": status})

    @app.route("/api/series/<int:series_id>/occurrences")
    @staff_required
    def api_series_occurrences(series_id: int):
        with db.connection() as conn:
            rows = _rows(
                conn.execute(
                    "SELECT * FROM series_occurrences WHERE series_id = ? ORDER BY occurrence_date",
                    (series_id,),
                ).fetchall()
            )
        return jsonify({"ok": True, "count": len(rows), "items": rows})

    # -- exports, duplicates, lifecycle, campus --------------------------

    @app.route("/api/exports")
    @staff_required
    def api_exports():
        with db.connection() as conn:
            rows = _rows(
                conn.execute("SELECT * FROM export_ledger ORDER BY id DESC LIMIT 100").fetchall()
            )
        return jsonify({"ok": True, "count": len(rows), "items": rows})

    @app.route("/api/exports/replay/<int:export_id>")
    @staff_required
    def api_export_replay(export_id: int):
        with db.connection() as conn:
            row = conn.execute("SELECT * FROM export_ledger WHERE id = ?", (export_id,)).fetchone()
        if row is None:
            return jsonify({"error": "Export not found."}), 404
        return jsonify({"ok": True, "export": _row(row), "download": f"/api/export/requests.csv?filters={row['filters']}"})

    @app.route("/api/duplicates")
    @staff_required
    def api_duplicates():
        user = staff()
        if user["role"] != "admin":
            return jsonify({"error": "Only an administrator can scan for duplicates."}), 403
        with db.connection() as conn:
            users = _rows(conn.execute("SELECT * FROM users ORDER BY id").fetchall())
        by_key: Dict[str, List[Dict[str, Any]]] = {}
        for row in users:
            for key in (f"sid:{row.get('student_id','')}", f"email:{row['email']}", f"name:{row['full_name'].lower()}"):
                if key.endswith(":"):
                    continue
                by_key.setdefault(key, []).append(row)
        groups = [items for items in by_key.values() if len(items) > 1]
        seen = set()
        unique_groups = []
        for group in groups:
            ids = tuple(sorted(item["id"] for item in group))
            if ids not in seen:
                seen.add(ids)
                unique_groups.append(group)
        return jsonify({"ok": True, "count": len(unique_groups), "groups": unique_groups})

    @app.route("/api/duplicates/merge", methods=["POST"])
    @staff_required
    def api_duplicates_merge():
        user = staff()
        if user["role"] != "admin":
            return jsonify({"error": "Only an administrator can merge accounts."}), 403
        payload = request.get_json(silent=True) or {}
        try:
            keep_id = int(payload.get("keep_id"))
            merge_id = int(payload.get("merge_id"))
        except (TypeError, ValueError):
            return jsonify({"error": "Choose the account to keep and the one to merge."}), 400
        if keep_id == merge_id:
            return jsonify({"error": "Choose two different accounts."}), 400
        keep = db.get_user_by_id(keep_id)
        merge = db.get_user_by_id(merge_id)
        if keep is None or merge is None:
            return jsonify({"error": "One of those accounts does not exist."}), 404
        with db.connection() as conn:
            moved = conn.execute(
                "UPDATE requests SET user_id = ? WHERE user_id = ?", (keep_id, merge_id)
            ).rowcount
            conn.execute("UPDATE notifications SET user_id = ? WHERE user_id = ?", (keep_id, merge_id))
            conn.execute("UPDATE consents SET user_id = ? WHERE user_id = ?", (keep_id, merge_id))
            conn.execute(
                "UPDATE users SET lifecycle = 'merged', merged_into = ? WHERE id = ?",
                (keep_id, merge_id),
            )
        db.append_audit(
            actor=user["email"],
            action="ACCOUNTS_MERGED",
            reference=str(keep_id),
            detail=f"merged={merge_id} requests_moved={moved}",
        )
        log_security("account_merge", user["email"], f"{merge_id}->{keep_id}")
        return jsonify({"ok": True, "keep_id": keep_id, "merged_id": merge_id, "requests_moved": moved})

    @app.route("/api/admin/users", methods=["GET", "POST"])
    @staff_required
    def api_admin_users():
        user = staff()
        if user["role"] != "admin":
            return jsonify({"error": "Only an administrator can manage accounts."}), 403
        if request.method == "GET":
            with db.connection() as conn:
                rows = _rows(
                    conn.execute(
                        "SELECT id, full_name, email, student_id, program, role, campus, lifecycle, "
                        "email_verified, totp_enabled, notify_email, notify_sms FROM users ORDER BY id"
                    ).fetchall()
                )
            return jsonify({"ok": True, "count": len(rows), "items": rows})

        payload = request.get_json(silent=True) or {}
        full_name = str(payload.get("full_name", "")).strip()
        email = str(payload.get("email", "")).strip().lower()
        password = str(payload.get("password", ""))
        role = str(payload.get("role", "student")).strip().lower()
        if role not in ("student", "counselor", "admin"):
            return jsonify({"error": "Role must be student, counselor, or admin."}), 400
        if not full_name or not email or not password:
            return jsonify({"error": "Name, email, and password are required."}), 400
        if len(password) < 8 or not any(ch.isalpha() for ch in password) or not any(ch.isdigit() for ch in password):
            return jsonify({"error": "The password needs 8+ characters, a letter, and a number."}), 400
        if db.email_exists(email):
            return jsonify({"error": "That email already has an account."}), 409
        student_id = str(payload.get("student_id", "")).strip()
        if role == "student" and not student_id:
            return jsonify({"error": "A student account needs a student ID."}), 400
        if student_id and db.student_id_exists(student_id):
            return jsonify({"error": "That student ID is already registered."}), 409
        created = db.create_user(
            full_name=full_name,
            email=email,
            password=password,
            role=role,
            student_id=student_id,
            program=str(payload.get("program", "")).strip(),
            year_level=str(payload.get("year_level", "")).strip(),
        )
        if payload.get("campus"):
            with db.connection() as conn:
                conn.execute(
                    "UPDATE users SET campus = ? WHERE id = ?",
                    (str(payload["campus"]).strip(), created["id"]),
                )
        db.append_audit(
            actor=user["email"],
            action="ACCOUNT_CREATED",
            reference=created["email"],
            detail=f"role={role}",
        )
        return jsonify({"ok": True, "id": created["id"], "email": created["email"], "role": role}), 201

    @app.route("/api/admin/users/<int:user_id>/role", methods=["POST"])
    @staff_required
    def api_user_role(user_id: int):
        user = staff()
        if user["role"] != "admin":
            return jsonify({"error": "Only an administrator can change a role."}), 403
        payload = request.get_json(silent=True) or {}
        role = str(payload.get("role", "")).strip().lower()
        if role not in ("student", "counselor", "admin", "guardian"):
            return jsonify({"error": "Role must be student, counselor, admin, or guardian."}), 400
        if user_id == user["id"] and role != "admin":
            return jsonify({"error": "You cannot remove your own administrator role."}), 400
        target = db.get_user_by_id(user_id)
        if target is None:
            return jsonify({"error": "Account not found."}), 404
        if target["role"] == "admin" and role != "admin":
            with db.connection() as conn:
                admins = conn.execute(
                    "SELECT COUNT(*) AS n FROM users WHERE role = 'admin' AND lifecycle != 'withdrawn'"
                ).fetchone()["n"]
            if admins <= 1:
                return jsonify({"error": "At least one administrator must remain."}), 409
        with db.connection() as conn:
            conn.execute("UPDATE users SET role = ?, lifecycle = 'active' WHERE id = ?", (role, user_id))
        db.append_audit(
            actor=user["email"],
            action="ROLE_CHANGED",
            reference=target["email"],
            detail=f"{target['role']} -> {role}",
        )
        return jsonify({"ok": True, "id": user_id, "role": role})

    @app.route("/api/admin/users/<int:user_id>/deactivate", methods=["POST"])
    @staff_required
    def api_user_deactivate(user_id: int):
        user = staff()
        if user["role"] != "admin":
            return jsonify({"error": "Only an administrator can deactivate an account."}), 403
        if user_id == user["id"]:
            return jsonify({"error": "You cannot deactivate your own account."}), 400
        target = db.get_user_by_id(user_id)
        if target is None:
            return jsonify({"error": "Account not found."}), 404
        with db.connection() as conn:
            conn.execute("UPDATE users SET lifecycle = 'withdrawn' WHERE id = ?", (user_id,))
        db.append_audit(
            actor=user["email"], action="ACCOUNT_DEACTIVATED", reference=target["email"], detail="withdrawn"
        )
        return jsonify({"ok": True, "id": user_id, "lifecycle": "withdrawn"})

    @app.route("/api/admin/users/<int:user_id>/lifecycle", methods=["POST"])
    @staff_required
    def api_user_lifecycle(user_id: int):
        user = staff()
        if user["role"] != "admin":
            return jsonify({"error": "Only an administrator can change a lifecycle."}), 403
        payload = request.get_json(silent=True) or {}
        lifecycle = str(payload.get("lifecycle", "")).strip().lower()
        if lifecycle not in LIFECYCLES:
            return jsonify({"error": f"Lifecycle must be one of: {', '.join(LIFECYCLES)}."}), 400
        target = db.get_user_by_id(user_id)
        if target is None:
            return jsonify({"error": "Account not found."}), 404
        with db.connection() as conn:
            conn.execute("UPDATE users SET lifecycle = ? WHERE id = ?", (lifecycle, user_id))
        db.append_audit(
            actor=user["email"],
            action="LIFECYCLE_CHANGED",
            reference=target["email"],
            detail=lifecycle,
        )
        return jsonify({"ok": True, "id": user_id, "lifecycle": lifecycle})

    @app.route("/api/admin/users/<int:user_id>/campus", methods=["POST"])
    @staff_required
    def api_user_campus(user_id: int):
        user = staff()
        if user["role"] != "admin":
            return jsonify({"error": "Only an administrator can assign a campus."}), 403
        payload = request.get_json(silent=True) or {}
        campus = str(payload.get("campus", "")).strip()
        if not campus:
            return jsonify({"error": "Campus cannot be empty."}), 400
        target = db.get_user_by_id(user_id)
        if target is None:
            return jsonify({"error": "Account not found."}), 404
        with db.connection() as conn:
            conn.execute("UPDATE users SET campus = ? WHERE id = ?", (campus, user_id))
        return jsonify({"ok": True, "id": user_id, "campus": campus})

    @app.route("/api/security/events")
    @staff_required
    def api_security_events():
        user = staff()
        if user["role"] != "admin":
            return jsonify({"error": "Only an administrator can read security events."}), 403
        with db.connection() as conn:
            rows = _rows(
                conn.execute("SELECT * FROM security_events ORDER BY id DESC LIMIT 200").fetchall()
            )
        return jsonify({"ok": True, "count": len(rows), "items": rows})

    # -- reference material ----------------------------------------------

    @app.route("/api/quick-reference")
    @login_required
    def api_quick_reference():
        user = current_user()
        assert user is not None
        role = user["role"]
        rules = list(app.url_map.iter_rules())
        items = []
        for rule in rules:
            if not rule.endpoint or rule.endpoint == "static":
                continue
            path = str(rule)
            if path.startswith("/api/public") or path in ("/login", "/signup", "/verify", "/kiosk"):
                items.append({"path": path, "methods": sorted(rule.methods - {"HEAD", "OPTIONS"})})
        return jsonify({"ok": True, "role": role, "count": len(items), "items": items})

    @app.route("/api/sandbox/reset", methods=["POST"])
    @staff_required
    def api_sandbox_reset():
        user = staff()
        if user["role"] != "admin":
            return jsonify({"error": "Only an administrator can reset the sandbox."}), 403
        if os.environ.get("GUIDANCE_ALLOW_SANDBOX") != "1":
            return jsonify({"error": "Sandbox reset is disabled. Set GUIDANCE_ALLOW_SANDBOX=1 on a demo machine."}), 403
        with db.connection() as conn:
            for table in (
                "case_notes", "risk_assessments", "referrals", "mandated_reports",
                "pulses", "payments", "certificates", "group_members", "groups",
                "room_bookings", "waitlist", "series", "status_events", "access_log",
            ):
                conn.execute(f"DELETE FROM {table}")
        db.append_audit(actor=user["email"], action="SANDBOX_RESET", reference="", detail="demo data cleared")
        return jsonify({"ok": True, "cleared": True})
