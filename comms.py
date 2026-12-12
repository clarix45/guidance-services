"""Outbox for email and SMS delivery.

The system never sends inside the request that created the message. Every
message is written to ``outbox`` first, then a worker (or an admin action)
delivers it. That keeps a slow or broken provider from failing a student's
request, and it gives the office a visible queue with retries.

Providers are optional:

* email — SMTP through ``SMTP_HOST`` / ``SMTP_PORT`` / ``SMTP_USER`` /
  ``SMTP_PASSWORD`` / ``SMTP_FROM``;
* SMS — an HTTP webhook in ``GUIDANCE_SMS_WEBHOOK`` with an optional
  ``GUIDANCE_SMS_TOKEN`` bearer header.

With no provider configured, or with ``GUIDANCE_OUTBOX_DRY_RUN=1``, delivery is
recorded without a network call. That is what the tests and the demo use.
"""

from __future__ import annotations

import json
import os
import smtplib
import urllib.request
from datetime import datetime
from email.message import EmailMessage
from typing import Any, Dict, List, Optional

from flask import jsonify, request

import database as db

SCHEMA = [
    """
    CREATE TABLE IF NOT EXISTS outbox (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        reference TEXT DEFAULT '',
        channel TEXT NOT NULL,
        recipient TEXT DEFAULT '',
        subject TEXT DEFAULT '',
        body TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'queued',
        attempts INTEGER NOT NULL DEFAULT 0,
        last_error TEXT DEFAULT '',
        created_at TEXT NOT NULL,
        sent_at TEXT DEFAULT ''
    )
    """,
]

USER_COLUMNS = {
    "notify_email": "INTEGER DEFAULT 1",
    "notify_sms": "INTEGER DEFAULT 0",
}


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
        conn.execute("CREATE INDEX IF NOT EXISTS idx_outbox_status ON outbox (status)")


def enqueue(
    *,
    user_id: Optional[int],
    reference: str,
    channel: str,
    recipient: str,
    subject: str,
    body: str,
) -> int:
    with db.connection() as conn:
        cursor = conn.execute(
            "INSERT INTO outbox (user_id, reference, channel, recipient, subject, body, created_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (user_id, reference, channel, recipient, subject, body, now()),
        )
        return int(cursor.lastrowid)


def notify_user(user_id: Optional[int], reference: str, title: str, message: str) -> List[int]:
    """Queue the channels the student opted into. Returns the outbox ids."""
    if not user_id:
        return []
    user = db.get_user_by_id(int(user_id))
    if user is None:
        return []
    ids: List[int] = []
    if int(user.get("notify_email", 1) or 0) == 1 and user.get("email"):
        ids.append(
            enqueue(
                user_id=user["id"],
                reference=reference,
                channel="email",
                recipient=user["email"],
                subject=title,
                body=message,
            )
        )
    if int(user.get("notify_sms", 0) or 0) == 1 and user.get("phone"):
        ids.append(
            enqueue(
                user_id=user["id"],
                reference=reference,
                channel="sms",
                recipient=user["phone"],
                subject=title,
                body=f"{title}: {message}",
            )
        )
    return ids


def _send_email(row: Dict[str, Any]) -> str:
    host = os.environ.get("SMTP_HOST", "")
    sender = os.environ.get("SMTP_FROM", "")
    if not host or not sender:
        return "queued: no SMTP provider configured"
    message = EmailMessage()
    message["From"] = sender
    message["To"] = row["recipient"]
    message["Subject"] = row["subject"]
    message.set_content(row["body"])
    port = int(os.environ.get("SMTP_PORT", "587"))
    with smtplib.SMTP(host, port, timeout=10) as smtp:
        smtp.ehlo()
        if os.environ.get("SMTP_USER"):
            smtp.starttls()
            smtp.login(os.environ["SMTP_USER"], os.environ.get("SMTP_PASSWORD", ""))
        smtp.send_message(message)
    return ""


def _send_sms(row: Dict[str, Any]) -> str:
    webhook = os.environ.get("GUIDANCE_SMS_WEBHOOK", "")
    if not webhook:
        return "queued: no SMS provider configured"
    payload = json.dumps({"to": row["recipient"], "message": row["body"]}).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    token = os.environ.get("GUIDANCE_SMS_TOKEN", "")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(webhook, data=payload, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=10) as response:
        if response.status >= 300:
            return f"provider returned {response.status}"
    return ""


def deliver(limit: int = 20) -> Dict[str, int]:
    dry_run = os.environ.get("GUIDANCE_OUTBOX_DRY_RUN") == "1"
    counts = {"sent": 0, "queued": 0, "failed": 0}
    with db.connection() as conn:
        rows = [
            {key: row[key] for key in row.keys()}
            for row in conn.execute(
                "SELECT * FROM outbox WHERE status IN ('queued', 'failed') AND attempts < 3 "
                "ORDER BY id LIMIT ?",
                (max(1, min(limit, 200)),),
            ).fetchall()
        ]

    for row in rows:
        error = ""
        if dry_run:
            error = ""
        elif row["channel"] == "email":
            try:
                error = _send_email(row)
            except Exception as exc:  # provider errors are recorded, never raised
                error = str(exc)[:300]
        elif row["channel"] == "sms":
            try:
                error = _send_sms(row)
            except Exception as exc:
                error = str(exc)[:300]
        else:
            error = f"unknown channel {row['channel']}"

        if error.startswith("queued:"):
            counts["queued"] += 1
            continue
        with db.connection() as conn:
            if error:
                attempts = int(row["attempts"]) + 1
                status = "failed" if attempts >= 3 else "queued"
                conn.execute(
                    "UPDATE outbox SET attempts = ?, status = ?, last_error = ? WHERE id = ?",
                    (attempts, status, error, row["id"]),
                )
                counts["failed" if status == "failed" else "queued"] += 1
            else:
                conn.execute(
                    "UPDATE outbox SET status = 'sent', sent_at = ?, last_error = '' WHERE id = ?",
                    (now(), row["id"]),
                )
                counts["sent"] += 1
    return counts


def register(app, ctx: Dict[str, Any]) -> None:
    current_user = ctx["current_user"]
    staff_required = ctx["staff_required"]

    @app.route("/api/outbox")
    @staff_required
    def api_outbox():
        user = current_user()
        assert user is not None
        if user["role"] != "admin":
            return jsonify({"error": "Only an administrator can read the delivery queue."}), 403
        status = (request.args.get("status") or "").strip()
        with db.connection() as conn:
            if status:
                rows = conn.execute(
                    "SELECT * FROM outbox WHERE status = ? ORDER BY id DESC LIMIT 200", (status,)
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM outbox ORDER BY id DESC LIMIT 200").fetchall()
        return jsonify({"ok": True, "count": len(rows), "items": [{k: r[k] for k in r.keys()} for r in rows]})

    @app.route("/api/outbox/flush", methods=["POST"])
    @staff_required
    def api_outbox_flush():
        user = current_user()
        assert user is not None
        if user["role"] != "admin":
            return jsonify({"error": "Only an administrator can run the delivery worker."}), 403
        result = deliver()
        db.append_audit(
            actor=user["email"],
            action="OUTBOX_FLUSH",
            reference="",
            detail=f"sent={result['sent']} queued={result['queued']} failed={result['failed']}",
        )
        return jsonify({"ok": True, **result})

    @app.route("/api/outbox/<int:item_id>/retry", methods=["POST"])
    @staff_required
    def api_outbox_retry(item_id: int):
        user = current_user()
        assert user is not None
        if user["role"] != "admin":
            return jsonify({"error": "Only an administrator can retry a delivery."}), 403
        with db.connection() as conn:
            cursor = conn.execute(
                "UPDATE outbox SET status = 'queued', attempts = 0, last_error = '' WHERE id = ?",
                (item_id,),
            )
        if cursor.rowcount == 0:
            return jsonify({"error": "Outbox item not found."}), 404
        return jsonify({"ok": True, "id": item_id, "status": "queued"})

    @app.route("/api/profile/notifications", methods=["POST"])
    @ctx["login_required"]
    def api_notification_preferences():
        user = current_user()
        assert user is not None
        payload = request.get_json(silent=True) or {}
        fields = {}
        for key in ("notify_email", "notify_sms"):
            if key in payload:
                fields[key] = 1 if payload.get(key) else 0
        if not fields:
            return jsonify({"error": "Send notify_email or notify_sms."}), 400
        with db.connection() as conn:
            sets = ", ".join(f"{key} = ?" for key in fields)
            conn.execute(f"UPDATE users SET {sets} WHERE id = ?", (*fields.values(), user["id"]))
        return jsonify({"ok": True, "preferences": fields})
