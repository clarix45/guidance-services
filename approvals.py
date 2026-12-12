"""Supervisor approvals for overrides and waivers.

Some actions should never be one person's click: forcing a priority, waiving a
fee, releasing a document without payment, or endorsing a scholarship. This
module records the request, the reason, and the decision, and it applies the
effect only after an administrator approves.

Kinds:

* ``priority-override`` changes the request priority after approval;
* ``fee-waiver`` writes a waiver row so the release gate opens;
* ``certificate-release`` records the approval; the release itself stays in the
  case file and still writes its own audit row;
* ``scholarship-endorsement`` is an auditable sign-off with no automatic effect.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from flask import jsonify, request

import database as db

KINDS = ("priority-override", "fee-waiver", "certificate-release", "scholarship-endorsement")
STATUSES = ("pending", "approved", "rejected")

SCHEMA = [
    """
    CREATE TABLE IF NOT EXISTS approvals (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        kind TEXT NOT NULL,
        reference TEXT NOT NULL,
        requested_by TEXT NOT NULL,
        reason TEXT NOT NULL,
        payload TEXT DEFAULT '',
        status TEXT NOT NULL DEFAULT 'pending',
        decided_by TEXT DEFAULT '',
        decision_note TEXT DEFAULT '',
        decided_at TEXT DEFAULT '',
        created_at TEXT NOT NULL
    )
    """,
]


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def init_schema(db_path: str = db.DB_PATH) -> None:
    with db.connection(db_path) as conn:
        for statement in SCHEMA:
            conn.execute(statement)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_approvals_status ON approvals (status)")


def register(app, ctx: Dict[str, Callable]) -> None:
    current_user = ctx["current_user"]
    staff_required = ctx["staff_required"]
    request_or_none = ctx["request_or_none"]
    rebuild = ctx.get("rebuild")

    @app.route("/api/approvals", methods=["GET", "POST"])
    @staff_required
    def api_approvals():
        user = current_user()
        assert user is not None
        if request.method == "GET":
            status = (request.args.get("status") or "").strip()
            with db.connection() as conn:
                if user["role"] != "admin":
                    rows = conn.execute(
                        "SELECT * FROM approvals WHERE requested_by = ? ORDER BY id DESC LIMIT 200",
                        (user["email"],),
                    ).fetchall()
                elif status:
                    rows = conn.execute(
                        "SELECT * FROM approvals WHERE status = ? ORDER BY id DESC LIMIT 200",
                        (status,),
                    ).fetchall()
                else:
                    rows = conn.execute("SELECT * FROM approvals ORDER BY id DESC LIMIT 200").fetchall()
            pending = sum(1 for row in rows if row["status"] == "pending")
            return jsonify(
                {
                    "ok": True,
                    "count": len(rows),
                    "pending": pending,
                    "items": [{key: row[key] for key in row.keys()} for row in rows],
                }
            )

        payload = request.get_json(silent=True) or {}
        kind = str(payload.get("kind", "")).strip().lower()
        reference = str(payload.get("reference", "")).strip().upper()
        reason = str(payload.get("reason", "")).strip()
        if kind not in KINDS:
            return jsonify({"error": f"Kind must be one of: {', '.join(KINDS)}."}), 400
        if not reason:
            return jsonify({"error": "State the reason for the request."}), 400
        record = request_or_none(reference)
        if record is None:
            return jsonify({"error": "Reference not found."}), 404
        with db.connection() as conn:
            duplicate = conn.execute(
                "SELECT id FROM approvals WHERE kind = ? AND reference = ? AND status = 'pending'",
                (kind, reference),
            ).fetchone()
        if duplicate is not None:
            return jsonify({"error": "That request is already waiting for a decision."}), 409

        detail = ""
        if kind == "priority-override":
            try:
                level = int(payload.get("level", 1))
            except (TypeError, ValueError):
                level = 1
            if level not in (1, 2):
                return jsonify({"error": "An override can only set P1 or P2."}), 400
            detail = f"level={level}"
        elif kind == "fee-waiver":
            detail = f"amount={payload.get('amount', 0)}"
        with db.connection() as conn:
            cursor = conn.execute(
                "INSERT INTO approvals (kind, reference, requested_by, reason, payload, created_at) "
                "VALUES (?,?,?,?,?,?)",
                (kind, reference, user["email"], reason, detail, now()),
            )
            approval_id = cursor.lastrowid
        db.append_audit(
            actor=user["email"],
            action="APPROVAL_REQUESTED",
            reference=reference,
            detail=f"{kind} approval={approval_id}",
        )
        return jsonify({"ok": True, "id": approval_id, "status": "pending"}), 201

    @app.route("/api/approvals/<int:approval_id>/decide", methods=["POST"])
    @staff_required
    def api_approval_decide(approval_id: int):
        user = current_user()
        assert user is not None
        if user["role"] != "admin":
            return jsonify({"error": "Only an administrator can decide an approval."}), 403
        payload = request.get_json(silent=True) or {}
        decision = str(payload.get("decision", "")).strip().lower()
        note = str(payload.get("note", "")).strip()
        if decision not in ("approve", "reject"):
            return jsonify({"error": "Decision must be approve or reject."}), 400
        if decision == "reject" and not note:
            return jsonify({"error": "Say why the request was rejected."}), 400
        with db.connection() as conn:
            row = conn.execute("SELECT * FROM approvals WHERE id = ?", (approval_id,)).fetchone()
            if row is None:
                return jsonify({"error": "Approval not found."}), 404
            if row["status"] != "pending":
                return jsonify({"error": f"That request is already {row['status']}."}), 409
            status = "approved" if decision == "approve" else "rejected"
            conn.execute(
                "UPDATE approvals SET status = ?, decided_by = ?, decision_note = ?, decided_at = ? "
                "WHERE id = ?",
                (status, user["email"], note, now(), approval_id),
            )

        if status == "approved":
            _apply(row, actor=user["email"], rebuild=rebuild)

        db.append_audit(
            actor=user["email"],
            action="APPROVAL_DECIDED",
            reference=row["reference"],
            detail=f"{row['kind']} approval={approval_id} {status}",
        )
        with db.connection() as conn:
            updated = conn.execute("SELECT * FROM approvals WHERE id = ?", (approval_id,)).fetchone()
        return jsonify({"ok": True, "approval": {key: updated[key] for key in updated.keys()}})


def _apply(row, *, actor: str, rebuild: Optional[Callable]) -> None:
    if row["kind"] == "priority-override":
        level = 1
        for part in (row["payload"] or "").split():
            if part.startswith("level="):
                try:
                    level = int(part.split("=", 1)[1])
                except ValueError:
                    level = 1
        db.update_request(
            row["reference"],
            {
                "priority_level": level,
                "priority_label": f"P{level} supervisor-approved override",
                "triage_lane": "counselor_now" if level == 1 else "priority",
            },
        )
        if rebuild:
            rebuild()
    elif row["kind"] == "fee-waiver":
        record = db.get_request(row["reference"])
        if record is not None:
            with db.connection() as conn:
                conn.execute(
                    "INSERT INTO payments (reference, amount, method, or_no, payer, kind, note, created_at) "
                    "VALUES (?,?,?,?,?,?,?,?)",
                    (
                        row["reference"],
                        0,
                        "waiver",
                        "",
                        record.get("student_name", ""),
                        "waiver",
                        f"Approved waiver by {actor}: {row['reason']}",
                        now(),
                    ),
                )
            db.append_audit(
                actor=actor,
                action="FEE_WAIVED",
                reference=row["reference"],
                detail="supervisor approval",
            )
