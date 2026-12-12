"""Bilingual interface labels and office settings.

The dictionary covers the labels a person actually reads in the console. Domain
words that must stay identical across the database, API, and screen — the
statuses ``New``, ``In Review``, ``Scheduled``, ``Completed``, ``Cancelled`` —
are deliberately not translated.

Office settings are stored in ``app_settings`` and read by the templates, so a
brand name or office-hours change needs no deploy.
"""

from __future__ import annotations

import json
import re
from typing import Any, Callable, Dict, Optional

from flask import jsonify, render_template, request

import database as db

LANGUAGES = ("en", "fil")

STRINGS: Dict[str, Dict[str, str]] = {
    "en": {
        "overview": "Overview",
        "new_request": "New request",
        "requests": "Requests",
        "my_requests": "My requests",
        "casework": "Casework",
        "queue": "Queue",
        "insights": "Insights",
        "activity": "Activity",
        "approvals": "Approvals",
        "calendar": "Calendar",
        "certificates": "Certificates",
        "users": "Users",
        "integrations": "Integrations",
        "outbox": "Outbox",
        "settings": "Settings",
        "records": "My records",
        "sign_out": "Sign out",
        "monitor": "Lobby monitor",
        "kiosk": "Walk-in kiosk",
        "status": "System status",
        "verify": "Verify a certificate",
        "call_next": "Call next",
        "refresh": "Refresh",
        "export_csv": "Export CSV",
        "search": "Search requests…",
        "my_records": "My records",
        "welcome": "Welcome back",
        "office_hours": "Office hours",
        "language": "Language",
        "save": "Save",
        "loading": "Loading…",
    },
    "fil": {
        "overview": "Pangkalahatan",
        "new_request": "Bagong kahilingan",
        "requests": "Mga kahilingan",
        "my_requests": "Aking mga kahilingan",
        "casework": "Kasong hawak",
        "queue": "Pila",
        "insights": "Pagsusuri",
        "activity": "Gawain",
        "approvals": "Mga pag-apruba",
        "calendar": "Kalendaryo",
        "certificates": "Mga sertipiko",
        "users": "Mga gumagamit",
        "integrations": "Mga integrasyon",
        "outbox": "Outbox",
        "settings": "Mga setting",
        "records": "Aking rekord",
        "sign_out": "Mag-sign out",
        "monitor": "Monitor sa lobby",
        "kiosk": "Kiosk ng walk-in",
        "status": "Kalagayan ng sistema",
        "verify": "I-verify ang sertipiko",
        "call_next": "Tawagin ang susunod",
        "refresh": "I-refresh",
        "export_csv": "I-export ang CSV",
        "search": "Maghanap ng kahilingan…",
        "my_records": "Aking rekord",
        "welcome": "Maligayang pagbabalik",
        "office_hours": "Oras ng opisina",
        "language": "Wika",
        "save": "I-save",
        "loading": "Naglo-load…",
    },
}

USER_COLUMNS = {"language": "TEXT DEFAULT 'en'"}

SETTING_DEFAULTS = {
    "brand_name": "Student Guidance Services",
    "office_hours": "Monday to Friday, 8:00 AM to 5:00 PM",
    "support_email": "guidance@school.edu",
    "sla_hours": "48",
}

FEE_SERVICES = ("Good Moral Certificate", "Certificate of Enrollment", "Certificate of Grades")


def init_schema(db_path: str = db.DB_PATH) -> None:
    with db.connection(db_path) as conn:
        existing = {row[1] for row in conn.execute("PRAGMA table_info(users)")}
        for name, spec in USER_COLUMNS.items():
            if name not in existing:
                conn.execute(f"ALTER TABLE users ADD COLUMN {name} {spec}")


def setting(key: str) -> str:
    with db.connection() as conn:
        row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
    return SETTING_DEFAULTS.get(key, "") if row is None else row["value"]


def set_setting(key: str, value: str) -> None:
    with db.connection() as conn:
        conn.execute(
            "INSERT INTO app_settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )


def get_language(user: Optional[Dict[str, Any]]) -> str:
    language = ((user or {}).get("language") or "en").lower()
    return language if language in LANGUAGES else "en"


def register(app, ctx: Dict[str, Callable]) -> None:
    current_user = ctx["current_user"]
    login_required = ctx["login_required"]
    staff_required = ctx["staff_required"]

    @app.route("/api/i18n")
    @login_required
    def api_i18n():
        user = current_user()
        assert user is not None
        language = get_language(user)
        return jsonify(
            {
                "ok": True,
                "language": language,
                "languages": list(LANGUAGES),
                "strings": STRINGS[language],
            }
        )

    @app.route("/api/profile/language", methods=["POST"])
    @login_required
    def api_profile_language():
        user = current_user()
        assert user is not None
        payload = request.get_json(silent=True) or {}
        language = str(payload.get("language", "")).strip().lower()
        if language not in LANGUAGES:
            return jsonify({"error": f"Language must be one of: {', '.join(LANGUAGES)}."}), 400
        with db.connection() as conn:
            conn.execute("UPDATE users SET language = ? WHERE id = ?", (language, user["id"]))
        db.append_audit(
            actor=user["email"], action="LANGUAGE_CHANGED", reference=user["email"], detail=language
        )
        return jsonify({"ok": True, "language": language})

    @app.route("/api/settings/public")
    def api_settings_public():
        return jsonify(
            {
                "ok": True,
                "brand_name": setting("brand_name"),
                "office_hours": setting("office_hours"),
                "support_email": setting("support_email"),
            }
        )

    @app.route("/api/admin/settings", methods=["GET", "PUT"])
    @staff_required
    def api_admin_settings():
        user = current_user()
        assert user is not None
        if user["role"] != "admin":
            return jsonify({"error": "Only an administrator can change office settings."}), 403
        if request.method == "GET":
            fees = {}
            for service in FEE_SERVICES:
                fees[service] = setting(f"fee:{service}") or ""
            return jsonify(
                {
                    "ok": True,
                    "brand_name": setting("brand_name"),
                    "office_hours": setting("office_hours"),
                    "support_email": setting("support_email"),
                    "sla_hours": setting("sla_hours"),
                    "fees": fees,
                }
            )

        payload = request.get_json(silent=True) or {}
        errors = {}
        updates: Dict[str, str] = {}
        if "brand_name" in payload:
            value = str(payload["brand_name"]).strip()
            if not 2 <= len(value) <= 60:
                errors["brand_name"] = "Brand name must be 2–60 characters."
            else:
                updates["brand_name"] = value
        if "office_hours" in payload:
            value = str(payload["office_hours"]).strip()
            if not 3 <= len(value) <= 120:
                errors["office_hours"] = "Office hours must be 3–120 characters."
            else:
                updates["office_hours"] = value
        if "support_email" in payload:
            value = str(payload["support_email"]).strip()
            if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", value):
                errors["support_email"] = "Enter a valid support email."
            else:
                updates["support_email"] = value
        if "sla_hours" in payload:
            try:
                hours = int(payload["sla_hours"])
            except (TypeError, ValueError):
                hours = -1
            if not 1 <= hours <= 168:
                errors["sla_hours"] = "SLA must be between 1 and 168 hours."
            else:
                updates["sla_hours"] = str(hours)
        fees = payload.get("fees") or {}
        if isinstance(fees, dict):
            for service in FEE_SERVICES:
                if service not in fees:
                    continue
                raw = fees[service]
                if raw in ("", None):
                    # Blank means "use the built-in schedule", not an error.
                    updates[f"fee:{service}"] = ""
                    continue
                try:
                    amount = float(raw)
                except (TypeError, ValueError):
                    errors[f"fee:{service}"] = "Fee must be a number."
                    continue
                if not 0 <= amount <= 10000:
                    errors[f"fee:{service}"] = "Fee must be between 0 and 10,000."
                else:
                    updates[f"fee:{service}"] = f"{amount:g}"
        if errors:
            return jsonify({"error": "Some settings were not saved.", "fields": errors}), 400
        if not updates:
            return jsonify({"error": "Send at least one setting."}), 400
        for key, value in updates.items():
            set_setting(key, value)
        db.append_audit(
            actor=user["email"],
            action="OFFICE_SETTINGS_CHANGED",
            reference="",
            detail=",".join(sorted(updates)),
        )
        return jsonify({"ok": True, "updated": sorted(updates)})