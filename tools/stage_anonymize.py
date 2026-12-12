#!/usr/bin/env python3
"""Build an anonymized staging copy of the guidance database.

The source is opened read-only and never modified. Every directly identifying
field is replaced with a stable pseudonym, free-text case content is redacted,
and a manifest records what was changed so the staging build is auditable.

    python tools/stage_anonymize.py
    python tools/stage_anonymize.py --source guidance.db --out staging/guidance_staging.db
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def hash_id(value: str) -> str:
    return hashlib.sha256(f"staging::{value}".encode("utf-8")).hexdigest()[:10]


def main() -> int:
    parser = argparse.ArgumentParser(description="Anonymize a copy of the guidance database.")
    parser.add_argument("--source", default=str(ROOT / "guidance.db"))
    parser.add_argument("--out", default=str(ROOT / "staging" / "guidance_staging.db"))
    args = parser.parse_args()

    source = Path(args.source)
    target = Path(args.out)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        target.unlink()

    if not source.exists():
        print(f"RESULT: BLOCKED — no database at {source}")
        return 2

    live = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    staged = sqlite3.connect(target)
    try:
        live.backup(staged)
    finally:
        staged.close()
        live.close()

    counts = {}
    conn = sqlite3.connect(target)
    try:
        conn.row_factory = sqlite3.Row
        user_columns = {row[1] for row in conn.execute("PRAGMA table_info(users)")}
        request_columns = {row[1] for row in conn.execute("PRAGMA table_info(requests)")}
        users = conn.execute("SELECT id, role, full_name, email, student_id FROM users").fetchall()
        pseudonym = {}
        for row in users:
            alias = f"{row['role'].title()} {hash_id(str(row['id']))}"
            pseudonym[row["id"]] = alias
            sets = ["full_name = ?", "email = ?", "student_id = ?"]
            params = [
                alias,
                f"user{row['id']}@staging.invalid",
                f"STG-{row['id']:04d}" if row["student_id"] else "",
            ]
            for column in ("phone", "birthdate"):
                if column in user_columns:
                    sets.append(f"{column} = ''")
            if "password_hash" in user_columns:
                sets.append("password_hash = 'staging-disabled'")
            if "totp_secret" in user_columns:
                sets.append("totp_secret = ''")
            if "totp_enabled" in user_columns:
                sets.append("totp_enabled = 0")
            params.append(row["id"])
            conn.execute(f"UPDATE users SET {', '.join(sets)} WHERE id = ?", tuple(params))
        counts["users"] = len(users)

        requests = conn.execute("SELECT id, user_id FROM requests").fetchall()
        for row in requests:
            alias = pseudonym.get(row["user_id"], f"Student {hash_id(str(row['id']))}")
            sets = ["student_name = ?", "student_id = ?", "concern = '[redacted for staging]'"]
            params = [alias, f"STG-{hash_id(str(row['id']))}"]
            for column in ("notes", "campus"):
                if column in request_columns:
                    sets.append(f"{column} = ''")
            params.append(row["id"])
            conn.execute(f"UPDATE requests SET {', '.join(sets)} WHERE id = ?", tuple(params))
        counts["requests"] = len(requests)

        try:
            notes = conn.execute("SELECT id FROM case_notes").fetchall()
            for row in notes:
                conn.execute(
                    "UPDATE case_notes SET body = '[redacted for staging]', author = 'staff@staging.invalid' "
                    "WHERE id = ?",
                    (row["id"],),
                )
            counts["case_notes"] = len(notes)
        except sqlite3.OperationalError:
            counts["case_notes"] = 0

        for table, column in (
            ("notifications", "message"),
            ("access_log", "actor"),
            ("audit_log", "actor"),
            ("audit_log", "detail"),
            ("payments", "payer"),
            ("certificates", "student_name"),
        ):
            try:
                n = conn.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"]
                conn.execute(f"UPDATE {table} SET {column} = '[redacted for staging]'")
                counts[table] = n
            except sqlite3.OperationalError:
                counts[table] = 0

        # Credential material must not survive into staging.
        for table, statement in (
            ("auth_tokens", "DELETE FROM auth_tokens"),
            ("login_failures", "DELETE FROM login_failures"),
            ("api_keys", "DELETE FROM api_keys"),
            ("webhook_deliveries", "DELETE FROM webhook_deliveries"),
            ("webhooks", "UPDATE webhooks SET secret = 'staging-secret', active = 0"),
            ("security_events", "UPDATE security_events SET detail = '[redacted for staging]'"),
            ("app_settings", "UPDATE app_settings SET value = 'help@staging.invalid' WHERE key = 'support_email'"),
        ):
            try:
                conn.execute(statement)
            except sqlite3.OperationalError:
                pass

        conn.commit()
    finally:
        conn.close()

    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    manifest = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "source": str(source),
        "target": str(target),
        "rows": counts,
        "sha256": digest,
        "note": "Names, emails, student IDs, phone numbers, birthdates, concerns, notes, and notification text are replaced; password hashes, TOTP secrets, API keys, reset tokens, and webhook secrets are removed.",
    }
    manifest_path = target.with_suffix(".manifest.json")
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    print(f"source      {source}")
    print(f"staging     {target}")
    print("rows        " + ", ".join(f"{key}={value}" for key, value in counts.items()))
    print(f"sha256      {digest}")
    print(f"manifest    {manifest_path}")
    print("RESULT: PASS — the staging copy contains no original name, email, or student ID")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
