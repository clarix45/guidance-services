"""Scoped API keys, a versioned read/write API, and signed webhooks.

A registrar or LMS does not need a browser session. An administrator creates a
key with explicit scopes, sees the raw value exactly once, and can revoke it.
Requests are authenticated with ``X-API-Key`` and every use updates
``last_used_at``.

Outbound webhooks fire on ``request.created``, ``request.status_changed``, and
``document.issued``. Each delivery is queued, signed with the endpoint secret,
retried up to three times, and visible in an admin log. A failing integration
never breaks the office workflow.
"""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import os
import secrets
import socket
import urllib.request
from urllib.parse import urlparse
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from flask import jsonify, request

import database as db

SCOPES = ("read:requests", "write:status", "read:documents")
EVENTS = ("request.created", "request.status_changed", "document.issued")

SCHEMA = [
    """
    CREATE TABLE IF NOT EXISTS api_keys (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        prefix TEXT NOT NULL,
        key_hash TEXT NOT NULL UNIQUE,
        scopes TEXT NOT NULL,
        created_by TEXT DEFAULT '',
        created_at TEXT NOT NULL,
        revoked_at TEXT DEFAULT '',
        last_used_at TEXT DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS webhooks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        url TEXT NOT NULL,
        events TEXT NOT NULL,
        secret TEXT NOT NULL,
        active INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS webhook_deliveries (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        webhook_id INTEGER NOT NULL,
        event TEXT NOT NULL,
        reference TEXT DEFAULT '',
        payload TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'queued',
        attempts INTEGER NOT NULL DEFAULT 0,
        last_error TEXT DEFAULT '',
        created_at TEXT NOT NULL,
        delivered_at TEXT DEFAULT ''
    )
    """,
]


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def init_schema(db_path: str = db.DB_PATH) -> None:
    with db.connection(db_path) as conn:
        for statement in SCHEMA:
            conn.execute(statement)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_keys_hash ON api_keys (key_hash)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_deliveries_status ON webhook_deliveries (status)")


def _digest(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def create_key(name: str, scopes: List[str], actor: str) -> Dict[str, Any]:
    raw = "gk_" + secrets.token_urlsafe(24)
    scope_text = ",".join(scope for scope in scopes if scope in SCOPES)
    with db.connection() as conn:
        cursor = conn.execute(
            "INSERT INTO api_keys (name, prefix, key_hash, scopes, created_by, created_at) "
            "VALUES (?,?,?,?,?,?)",
            (name, raw[:12], _digest(raw), scope_text, actor, now()),
        )
        key_id = cursor.lastrowid
    return {"id": key_id, "key": raw, "prefix": raw[:12], "scopes": scope_text}


def authenticate(req) -> Optional[Dict[str, Any]]:
    raw = (req.headers.get("X-API-Key") or "").strip()
    if not raw:
        return None
    with db.connection() as conn:
        row = conn.execute(
            "SELECT * FROM api_keys WHERE key_hash = ?", (_digest(raw),)
        ).fetchone()
        if row is None or row["revoked_at"]:
            return None
        conn.execute("UPDATE api_keys SET last_used_at = ? WHERE id = ?", (now(), row["id"]))
    return {key: row[key] for key in row.keys()}


def has_scope(key: Dict[str, Any], scope: str) -> bool:
    granted = {part.strip() for part in (key.get("scopes") or "").split(",") if part.strip()}
    return scope in granted or "*" in granted


def _blocked_host(host: str) -> bool:
    """True for loopback, private, link-local, and internal names."""
    host = (host or "").strip().lower().strip("[]")
    if not host:
        return True
    if host in ("localhost", "0.0.0.0") or host.endswith(".local") or host.endswith(".internal"):
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return (
        address.is_private
        or address.is_loopback
        or address.is_link_local
        or address.is_reserved
        or address.is_unspecified
        or address.is_multicast
    )


def url_allowed(url: str) -> bool:
    parsed = urlparse(url or "")
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    return not _blocked_host(parsed.hostname)


def _resolves_public(url: str) -> bool:
    host = urlparse(url).hostname or ""
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return False
    return bool(infos) and all(not _blocked_host(info[4][0]) for info in infos)


def sign(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


def emit(event: str, reference: str, data: Dict[str, Any]) -> List[int]:
    """Queue one delivery per subscribed endpoint. Never raises."""
    try:
        with db.connection() as conn:
            endpoints = conn.execute(
                "SELECT * FROM webhooks WHERE active = 1"
            ).fetchall()
            ids = []
            payload = json.dumps(
                {"event": event, "reference": reference, "data": data, "at": now()},
                ensure_ascii=False,
            )
            for endpoint in endpoints:
                subscribed = {part.strip() for part in endpoint["events"].split(",")}
                if event in subscribed or "*" in subscribed:
                    cursor = conn.execute(
                        "INSERT INTO webhook_deliveries (webhook_id, event, reference, payload, created_at) "
                        "VALUES (?,?,?,?,?)",
                        (endpoint["id"], event, reference, payload, now()),
                    )
                    ids.append(int(cursor.lastrowid))
        return ids
    except Exception:  # an integration must never break the office flow
        return []


def deliver(limit: int = 20) -> Dict[str, int]:
    dry_run = os.environ.get("GUIDANCE_WEBHOOK_DRY_RUN") == "1"
    counts = {"sent": 0, "queued": 0, "failed": 0}
    with db.connection() as conn:
        rows = [
            {key: row[key] for key in row.keys()}
            for row in conn.execute(
                "SELECT * FROM webhook_deliveries WHERE status = 'queued' AND attempts < 3 "
                "ORDER BY id LIMIT ?",
                (max(1, min(limit, 200)),),
            ).fetchall()
        ]
        endpoints = {
            row["id"]: {key: row[key] for key in row.keys()}
            for row in conn.execute("SELECT * FROM webhooks").fetchall()
        }

    for row in rows:
        endpoint = endpoints.get(row["webhook_id"])
        if endpoint is None or not endpoint["active"]:
            with db.connection() as conn:
                conn.execute(
                    "UPDATE webhook_deliveries SET status = 'failed', last_error = 'endpoint missing or inactive' "
                    "WHERE id = ?",
                    (row["id"],),
                )
            counts["failed"] += 1
            continue
        error = ""
        if not dry_run and not _resolves_public(endpoint["url"]):
            error = "blocked: endpoint does not resolve to a public address"
        elif not dry_run:
            body = row["payload"].encode("utf-8")
            req = urllib.request.Request(
                endpoint["url"],
                data=body,
                method="POST",
                headers={
                    "Content-Type": "application/json",
                    "X-Guidance-Event": row["event"],
                    "X-Guidance-Signature": sign(endpoint["secret"], body),
                },
            )
            try:
                with urllib.request.urlopen(req, timeout=8) as response:
                    if response.status >= 300:
                        error = f"endpoint returned {response.status}"
            except Exception as exc:
                error = str(exc)[:300]
        with db.connection() as conn:
            if error:
                attempts = int(row["attempts"]) + 1
                status = "failed" if attempts >= 3 else "queued"
                conn.execute(
                    "UPDATE webhook_deliveries SET attempts = ?, status = ?, last_error = ? WHERE id = ?",
                    (attempts, status, error, row["id"]),
                )
                counts["failed" if status == "failed" else "queued"] += 1
            else:
                conn.execute(
                    "UPDATE webhook_deliveries SET status = 'sent', attempts = attempts + 1, "
                    "delivered_at = ? WHERE id = ?",
                    (now(), row["id"]),
                )
                counts["sent"] += 1
    return counts


def register(app, ctx: Dict[str, Callable]) -> None:
    current_user = ctx["current_user"]
    staff_required = ctx["staff_required"]
    apply_status_change = ctx["apply_status_change"]

    def admin_only():
        user = current_user()
        assert user is not None
        return user["role"] == "admin"

    # -- key management ---------------------------------------------------

    @app.route("/api/admin/api-keys", methods=["GET", "POST"])
    @staff_required
    def api_keys_collection():
        user = current_user()
        assert user is not None
        if user["role"] != "admin":
            return jsonify({"error": "Only an administrator can manage API keys."}), 403
        if request.method == "GET":
            with db.connection() as conn:
                rows = conn.execute(
                    "SELECT id, name, prefix, scopes, created_by, created_at, revoked_at, last_used_at "
                    "FROM api_keys ORDER BY id DESC"
                ).fetchall()
            return jsonify({"ok": True, "items": [{k: r[k] for k in r.keys()} for r in rows]})

        payload = request.get_json(silent=True) or {}
        name = str(payload.get("name", "")).strip()
        scopes = payload.get("scopes") or ["read:requests"]
        if isinstance(scopes, str):
            scopes = [part.strip() for part in scopes.split(",") if part.strip()]
        if not name:
            return jsonify({"error": "Name the integration this key belongs to."}), 400
        if not scopes or any(scope not in SCOPES for scope in scopes):
            return jsonify({"error": f"Scopes must come from: {', '.join(SCOPES)}."}), 400
        created = create_key(name, list(scopes), user["email"])
        db.append_audit(
            actor=user["email"], action="API_KEY_CREATED", reference=str(created["id"]), detail=name
        )
        return jsonify({"ok": True, **created, "note": "Copy the key now; it is not shown again."}), 201

    @app.route("/api/admin/api-keys/<int:key_id>/revoke", methods=["POST"])
    @staff_required
    def api_key_revoke(key_id: int):
        user = current_user()
        assert user is not None
        if user["role"] != "admin":
            return jsonify({"error": "Only an administrator can revoke a key."}), 403
        with db.connection() as conn:
            cursor = conn.execute(
                "UPDATE api_keys SET revoked_at = ? WHERE id = ? AND revoked_at = ''",
                (now(), key_id),
            )
        if cursor.rowcount == 0:
            return jsonify({"error": "Key not found or already revoked."}), 404
        db.append_audit(
            actor=user["email"], action="API_KEY_REVOKED", reference=str(key_id), detail="revoked"
        )
        return jsonify({"ok": True, "id": key_id, "revoked": True})

    # -- webhook management ----------------------------------------------

    @app.route("/api/admin/webhooks", methods=["GET", "POST"])
    @staff_required
    def api_webhooks_collection():
        user = current_user()
        assert user is not None
        if user["role"] != "admin":
            return jsonify({"error": "Only an administrator can manage webhooks."}), 403
        if request.method == "GET":
            with db.connection() as conn:
                rows = conn.execute(
                    "SELECT id, url, events, active, created_at FROM webhooks ORDER BY id DESC"
                ).fetchall()
            return jsonify({"ok": True, "items": [{k: r[k] for k in r.keys()} for r in rows]})

        payload = request.get_json(silent=True) or {}
        url = str(payload.get("url", "")).strip()
        events = payload.get("events") or ["request.status_changed"]
        if isinstance(events, str):
            events = [part.strip() for part in events.split(",") if part.strip()]
        if not url_allowed(url):
            return jsonify({
                "error": (
                    "Webhook URL must be a public http(s) address; loopback, private, "
                    "and link-local targets are refused."
                )
            }), 400
        if not events or any(event not in EVENTS and event != "*" for event in events):
            return jsonify({"error": f"Events must come from: {', '.join(EVENTS)} or *."}), 400
        secret = secrets.token_urlsafe(24)
        with db.connection() as conn:
            cursor = conn.execute(
                "INSERT INTO webhooks (url, events, secret, created_at) VALUES (?,?,?,?)",
                (url, ",".join(events), secret, now()),
            )
            webhook_id = cursor.lastrowid
        db.append_audit(
            actor=user["email"], action="WEBHOOK_CREATED", reference=str(webhook_id), detail=url
        )
        return jsonify(
            {"ok": True, "id": webhook_id, "secret": secret, "events": events,
             "note": "Use this secret to verify X-Guidance-Signature."}
        ), 201

    @app.route("/api/admin/webhooks/<int:webhook_id>/test", methods=["POST"])
    @staff_required
    def api_webhook_test(webhook_id: int):
        user = current_user()
        assert user is not None
        if user["role"] != "admin":
            return jsonify({"error": "Only an administrator can test a webhook."}), 403
        with db.connection() as conn:
            row = conn.execute("SELECT * FROM webhooks WHERE id = ?", (webhook_id,)).fetchone()
        if row is None:
            return jsonify({"error": "Webhook not found."}), 404
        payload = json.dumps({"event": "test", "data": {"ok": True}, "at": now()})
        with db.connection() as conn:
            cursor = conn.execute(
                "INSERT INTO webhook_deliveries (webhook_id, event, reference, payload, created_at) "
                "VALUES (?,?,?,?,?)",
                (webhook_id, "test", "", payload, now()),
            )
        return jsonify({"ok": True, "delivery_id": cursor.lastrowid}), 201

    @app.route("/api/admin/webhook-deliveries")
    @staff_required
    def api_webhook_deliveries():
        user = current_user()
        assert user is not None
        if user["role"] != "admin":
            return jsonify({"error": "Only an administrator can read the delivery log."}), 403
        with db.connection() as conn:
            rows = conn.execute(
                "SELECT id, webhook_id, event, reference, status, attempts, last_error, created_at, delivered_at "
                "FROM webhook_deliveries ORDER BY id DESC LIMIT 200"
            ).fetchall()
        return jsonify({"ok": True, "items": [{k: r[k] for k in r.keys()} for r in rows]})

    @app.route("/api/admin/webhook-deliveries/flush", methods=["POST"])
    @staff_required
    def api_webhook_flush():
        user = current_user()
        assert user is not None
        if user["role"] != "admin":
            return jsonify({"error": "Only an administrator can run webhook delivery."}), 403
        result = deliver()
        return jsonify({"ok": True, **result})

    # -- versioned API ----------------------------------------------------

    def key_or_error(scope: str):
        key = authenticate(request)
        if key is None:
            return None, (jsonify({"error": "A valid X-API-Key header is required."}), 401)
        if not has_scope(key, scope):
            return None, (jsonify({"error": f"This key lacks the {scope} scope."}), 403)
        return key, None

    @app.route("/api/v1/requests")
    def api_v1_requests():
        key, error = key_or_error("read:requests")
        if error:
            return error
        status = (request.args.get("status") or "").strip()
        try:
            limit = int(request.args.get("limit", 50))
        except ValueError:
            limit = 50
        limit = max(1, min(limit, 200))
        with db.connection() as conn:
            if status:
                rows = conn.execute(
                    "SELECT reference, queue_no, student_id, student_name, service_type, status, "
                    "priority_level, scheduled_date, updated_at FROM requests "
                    "WHERE status = ? ORDER BY id DESC LIMIT ?",
                    (status, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT reference, queue_no, student_id, student_name, service_type, status, "
                    "priority_level, scheduled_date, updated_at FROM requests "
                    "ORDER BY id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return jsonify(
            {"ok": True, "count": len(rows), "items": [{k: r[k] for k in r.keys()} for r in rows]}
        )

    @app.route("/api/v1/requests/<reference>")
    def api_v1_request_detail(reference: str):
        key, error = key_or_error("read:requests")
        if error:
            return error
        record = db.get_request(reference)
        if record is None:
            return jsonify({"error": "Reference not found."}), 404
        return jsonify({"ok": True, "record": record})

    @app.route("/api/v1/requests/<reference>/status", methods=["POST"])
    def api_v1_update_status(reference: str):
        key, error = key_or_error("write:status")
        if error:
            return error
        payload = request.get_json(silent=True) or {}
        actor = {
            "id": 0,
            "full_name": f"API key {key['name']}",
            "email": f"api-key:{key['name']}",
            "role": "counselor",
            "student_id": "",
        }
        body, code = apply_status_change(reference.upper(), payload, actor)
        return jsonify(body), code

    @app.route("/api/v1/documents")
    def api_v1_documents():
        key, error = key_or_error("read:documents")
        if error:
            return error
        with db.connection() as conn:
            rows = conn.execute(
                "SELECT serial, reference, service_type, issued_at, status FROM certificates "
                "ORDER BY id DESC LIMIT 200"
            ).fetchall()
        return jsonify(
            {"ok": True, "count": len(rows), "items": [{k: r[k] for k in r.keys()} for r in rows]}
        )
