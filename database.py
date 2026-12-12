"""SQLite persistence layer for the Guidance Services system.

Three tables carry the workflow:

    users          accounts (student / counselor / admin) with hashed passwords
    requests       one row per guidance request, including its triage result
    notifications  durable in-app notification feed
    audit_log      who changed what, for accountability

The database is the source of truth. The in-memory queues and hash indexes in
``app.py`` are rebuilt from these rows on start-up.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from decision_tree import triage_request

DB_PATH = os.environ.get(
    "GUIDANCE_DB",
    str(Path(__file__).resolve().parent / "guidance.db"),
)

PBKDF2_ROUNDS = 120_000


# ---------------------------------------------------------------------------
# Connection and schema
# ---------------------------------------------------------------------------


def get_connection(db_path: str = DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def connection(db_path: str = DB_PATH):
    """Open a connection, commit on success, and always close it."""
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _row(row: Optional[sqlite3.Row]) -> Optional[Dict[str, Any]]:
    return None if row is None else {key: row[key] for key in row.keys()}


def _rows(rows: Iterable[sqlite3.Row]) -> List[Dict[str, Any]]:
    return [{key: row[key] for key in row.keys()} for row in rows]


def init_db(db_path: str = DB_PATH) -> None:
    with connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                student_id TEXT DEFAULT '',
                program TEXT DEFAULT '',
                year_level TEXT DEFAULT '',
                role TEXT NOT NULL DEFAULT 'student',
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                reference TEXT UNIQUE NOT NULL,
                queue_no TEXT UNIQUE NOT NULL,
                user_id INTEGER,
                student_id TEXT NOT NULL,
                student_name TEXT NOT NULL,
                program TEXT DEFAULT '',
                year_level TEXT DEFAULT '',
                service_type TEXT NOT NULL,
                concern TEXT DEFAULT '',
                crisis_flag INTEGER DEFAULT 0,
                graduating INTEGER DEFAULT 0,
                days_to_deadline INTEGER DEFAULT 30,
                priority_level INTEGER NOT NULL DEFAULT 3,
                priority_label TEXT DEFAULT '',
                triage_lane TEXT DEFAULT '',
                triage_path TEXT DEFAULT '[]',
                status TEXT NOT NULL DEFAULT 'New',
                counselor TEXT DEFAULT '',
                scheduled_date TEXT DEFAULT '',
                scheduled_time TEXT DEFAULT '',
                notes TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users (id)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                request_id INTEGER,
                reference TEXT DEFAULT '',
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users (id)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                actor TEXT DEFAULT '',
                action TEXT NOT NULL,
                reference TEXT DEFAULT '',
                detail TEXT DEFAULT '',
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS reflections (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                prompt_id TEXT NOT NULL,
                prompt_title TEXT NOT NULL,
                category TEXT NOT NULL,
                body TEXT NOT NULL,
                mood TEXT DEFAULT '',
                shared INTEGER DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users (id)
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_requests_status ON requests (status)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_requests_user ON requests (user_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications (user_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_reflections_user ON reflections (user_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_reflections_shared ON reflections (shared)")

# ---------------------------------------------------------------------------
# Passwords
# ---------------------------------------------------------------------------


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt), PBKDF2_ROUNDS
    ).hex()
    return f"pbkdf2${PBKDF2_ROUNDS}${salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, rounds, salt, digest = stored.split("$")
    except ValueError:
        return False
    if scheme != "pbkdf2":
        return False
    candidate = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt), int(rounds)
    ).hex()
    return secrets.compare_digest(candidate, digest)


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------


def create_user(
    *,
    full_name: str,
    email: str,
    password: str,
    role: str = "student",
    student_id: str = "",
    program: str = "",
    year_level: str = "",
    db_path: str = DB_PATH,
) -> Dict[str, Any]:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO users (full_name, email, student_id, program, year_level,
                               role, password_hash, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                full_name.strip(),
                email.strip().lower(),
                student_id.strip(),
                program.strip(),
                year_level.strip(),
                role,
                hash_password(password),
                now,
            ),
        )
        user_id = cursor.lastrowid
    return get_user_by_id(int(user_id), db_path=db_path)  # type: ignore[arg-type]


def get_user_by_email(email: str, db_path: str = DB_PATH) -> Optional[Dict[str, Any]]:
    with connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE email = ?", (email.strip().lower(),)
        ).fetchone()
    return _row(row)


def get_user_by_id(user_id: int, db_path: str = DB_PATH) -> Optional[Dict[str, Any]]:
    with connection(db_path) as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return _row(row)


def email_exists(email: str, db_path: str = DB_PATH) -> bool:
    """True when an account already uses this email (case-insensitive)."""
    with connection(db_path) as conn:
        row = conn.execute(
            "SELECT 1 AS found FROM users WHERE email = ? LIMIT 1",
            (email.strip().lower(),),
        ).fetchone()
    return row is not None


def student_id_exists(student_id: str, db_path: str = DB_PATH) -> bool:
    """True when this student ID is already linked to an account."""
    student_id = student_id.strip()
    if not student_id:
        return False
    with connection(db_path) as conn:
        row = conn.execute(
            "SELECT 1 AS found FROM users WHERE student_id = ? LIMIT 1",
            (student_id,),
        ).fetchone()
    return row is not None


def list_programs(db_path: str = DB_PATH) -> List[str]:
    """Programs already present in the data, so the sign-up form can suggest them."""
    with connection(db_path) as conn:
        rows = conn.execute(
            "SELECT DISTINCT program FROM requests WHERE program <> '' ORDER BY program"
        ).fetchall()
    return [row["program"] for row in rows]


# ---------------------------------------------------------------------------
# Reflections (the guided prompt library writes here)
# ---------------------------------------------------------------------------


def create_reflection(
    *,
    user_id: int,
    prompt_id: str,
    prompt_title: str,
    category: str,
    body: str,
    mood: str = "",
    shared: bool = False,
    db_path: str = DB_PATH,
) -> Dict[str, Any]:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO reflections
                (user_id, prompt_id, prompt_title, category, body, mood, shared, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                prompt_id,
                prompt_title,
                category,
                body,
                mood.strip(),
                1 if shared else 0,
                now,
            ),
        )
        reflection_id = int(cursor.lastrowid)  # type: ignore[arg-type]
        row = conn.execute(
            "SELECT * FROM reflections WHERE id = ?", (reflection_id,)
        ).fetchone()
    return _row(row) or {}


def list_reflections(
    *,
    user_id: Optional[int] = None,
    shared_only: bool = False,
    category: str = "",
    limit: int = 100,
    db_path: str = DB_PATH,
) -> List[Dict[str, Any]]:
    clauses = []
    params: List[Any] = []
    if user_id is not None:
        clauses.append("r.user_id = ?")
        params.append(user_id)
    if shared_only:
        clauses.append("r.shared = 1")
    if category:
        clauses.append("r.category = ?")
        params.append(category)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(max(1, min(int(limit), 500)))
    with connection(db_path) as conn:
        rows = conn.execute(
            f"""
            SELECT r.*, u.full_name AS student_name, u.student_id AS student_number
            FROM reflections r
            LEFT JOIN users u ON u.id = r.user_id
            {where}
            ORDER BY r.id DESC
            LIMIT ?
            """,
            params,
        ).fetchall()
    return _rows(rows)


def reflection_summary(db_path: str = DB_PATH) -> Dict[str, Any]:
    """Counts used by the staff dashboard and the student header."""
    with connection(db_path) as conn:
        total = conn.execute("SELECT COUNT(*) AS n FROM reflections").fetchone()["n"]
        shared = conn.execute(
            "SELECT COUNT(*) AS n FROM reflections WHERE shared = 1"
        ).fetchone()["n"]
        students = conn.execute(
            "SELECT COUNT(DISTINCT user_id) AS n FROM reflections"
        ).fetchone()["n"]
        rows = conn.execute(
            "SELECT category, COUNT(*) AS n FROM reflections GROUP BY category"
        ).fetchall()
    return {
        "total": int(total),
        "shared": int(shared),
        "students": int(students),
        "by_category": {row["category"]: int(row["n"]) for row in rows},
    }


# ---------------------------------------------------------------------------
# Requests
# ---------------------------------------------------------------------------


def next_sequence(db_path: str = DB_PATH) -> int:
    with connection(db_path) as conn:
        row = conn.execute("SELECT COUNT(*) AS total FROM requests").fetchone()
    return int(row["total"]) + 1


def create_request(
    *,
    user_id: Optional[int],
    student_id: str,
    student_name: str,
    service_type: str,
    program: str = "",
    year_level: str = "",
    concern: str = "",
    crisis_flag: bool = False,
    graduating: bool = False,
    days_to_deadline: int = 30,
    priority_level: int = 3,
    priority_label: str = "",
    triage_lane: str = "",
    triage_path: Optional[List[str]] = None,
    status: str = "New",
    db_path: str = DB_PATH,
) -> Dict[str, Any]:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    sequence = next_sequence(db_path)
    year = datetime.now().year
    reference = f"GR-{year}-{sequence:04d}"
    queue_no = f"G-{sequence:04d}"

    with connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO requests (
                reference, queue_no, user_id, student_id, student_name, program,
                year_level, service_type, concern, crisis_flag, graduating,
                days_to_deadline, priority_level, priority_label, triage_lane,
                triage_path, status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                reference,
                queue_no,
                user_id,
                student_id,
                student_name,
                program,
                year_level,
                service_type,
                concern,
                1 if crisis_flag else 0,
                1 if graduating else 0,
                int(days_to_deadline),
                int(priority_level),
                priority_label,
                triage_lane,
                json.dumps(triage_path or [], ensure_ascii=False),
                status,
                now,
                now,
            ),
        )
        request_id = int(cursor.lastrowid)  # type: ignore[arg-type]
    record = get_request(reference, db_path=db_path)
    assert record is not None
    record["id"] = request_id
    return record


def get_request(reference: str, db_path: str = DB_PATH) -> Optional[Dict[str, Any]]:
    with connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM requests WHERE reference = ? OR queue_no = ?",
            (reference.strip(), reference.strip()),
        ).fetchone()
    record = _row(row)
    if record:
        record["triage_path"] = json.loads(record.get("triage_path") or "[]")
    return record


def list_requests(
    *,
    user_id: Optional[int] = None,
    status: Optional[str] = None,
    limit: Optional[int] = None,
    db_path: str = DB_PATH,
) -> List[Dict[str, Any]]:
    query = "SELECT * FROM requests"
    clauses: List[str] = []
    params: List[Any] = []
    if user_id is not None:
        clauses.append("user_id = ?")
        params.append(user_id)
    if status is not None:
        clauses.append("status = ?")
        params.append(status)
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    query += " ORDER BY id DESC"
    if limit is not None:
        query += " LIMIT ?"
        params.append(limit)
    with connection(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
    records = _rows(rows)
    for record in records:
        record["triage_path"] = json.loads(record.get("triage_path") or "[]")
    return records


def update_request(reference: str, fields: Dict[str, Any], db_path: str = DB_PATH) -> Optional[Dict[str, Any]]:
    allowed = {
        "status",
        "counselor",
        "scheduled_date",
        "scheduled_time",
        "notes",
        "priority_level",
        "priority_label",
        "triage_lane",
    }
    updates = {key: value for key, value in fields.items() if key in allowed}
    if not updates:
        return get_request(reference, db_path=db_path)
    updates["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    assignments = ", ".join(f"{key} = ?" for key in updates)
    params = list(updates.values()) + [reference]
    with connection(db_path) as conn:
        conn.execute(f"UPDATE requests SET {assignments} WHERE reference = ?", params)
    return get_request(reference, db_path=db_path)


def request_counts(db_path: str = DB_PATH) -> Dict[str, int]:
    with connection(db_path) as conn:
        total = conn.execute("SELECT COUNT(*) AS total FROM requests").fetchone()["total"]
        rows = conn.execute(
            "SELECT status, COUNT(*) AS total FROM requests GROUP BY status"
        ).fetchall()
        priority = conn.execute(
            "SELECT priority_level, COUNT(*) AS total FROM requests GROUP BY priority_level"
        ).fetchall()
    counts = {"total": int(total)}
    for row in rows:
        counts[str(row["status"])] = int(row["total"])
    for row in priority:
        counts[f"priority_{row['priority_level']}"] = int(row["total"])
    return counts


# ---------------------------------------------------------------------------
# Notifications and audit
# ---------------------------------------------------------------------------


def insert_notification(
    *,
    user_id: Optional[int],
    title: str,
    message: str,
    request_id: Optional[int] = None,
    reference: str = "",
    db_path: str = DB_PATH,
) -> Dict[str, Any]:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO notifications (user_id, request_id, reference, title, message, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (user_id, request_id, reference, title, message, now),
        )
        notification_id = int(cursor.lastrowid)  # type: ignore[arg-type]
    return {
        "id": notification_id,
        "user_id": user_id,
        "request_id": request_id,
        "reference": reference,
        "title": title,
        "message": message,
        "created_at": now,
    }


def list_notifications(
    *,
    user_id: Optional[int] = None,
    limit: int = 20,
    db_path: str = DB_PATH,
) -> List[Dict[str, Any]]:
    query = "SELECT * FROM notifications"
    params: List[Any] = []
    if user_id is not None:
        query += " WHERE user_id = ?"
        params.append(user_id)
    query += " ORDER BY id DESC LIMIT ?"
    params.append(limit)
    with connection(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
    return _rows(rows)


def append_audit(
    *,
    actor: str,
    action: str,
    reference: str = "",
    detail: str = "",
    db_path: str = DB_PATH,
) -> None:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with connection(db_path) as conn:
        conn.execute(
            "INSERT INTO audit_log (actor, action, reference, detail, created_at) VALUES (?, ?, ?, ?, ?)",
            (actor, action, reference, detail, now),
        )


def list_audit(limit: int = 50, db_path: str = DB_PATH) -> List[Dict[str, Any]]:
    with connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return _rows(rows)


# ---------------------------------------------------------------------------
# Seeds
# ---------------------------------------------------------------------------


SEED_USERS = [
    {
        "full_name": "Guidance Administrator",
        "email": "admin@guidance.edu",
        "password": "admin123",
        "role": "admin",
    },
    {
        "full_name": "Ms. Elena Cruz",
        "email": "counselor@guidance.edu",
        "password": "counselor123",
        "role": "counselor",
    },
    {
        "full_name": "Juan Dela Cruz",
        "email": "student@guidance.edu",
        "password": "student123",
        "role": "student",
        "student_id": "2025-0001",
        "program": "BSIS",
        "year_level": "2nd Year",
    },
]


def seed_default_users(db_path: str = DB_PATH) -> None:
    for seed in SEED_USERS:
        if get_user_by_email(seed["email"], db_path=db_path) is None:
            create_user(
                full_name=seed["full_name"],
                email=seed["email"],
                password=seed["password"],
                role=seed["role"],
                student_id=seed.get("student_id", ""),
                program=seed.get("program", ""),
                year_level=seed.get("year_level", ""),
                db_path=db_path,
            )


def initialize(db_path: str = DB_PATH) -> None:
    init_db(db_path)
    seed_default_users(db_path)


# ---------------------------------------------------------------------------
# Sample dataset loader (used by the CLI tool and the serverless demo)
# ---------------------------------------------------------------------------


def load_sample_dataset(csv_path: str, db_path: str = DB_PATH) -> int:
    """Insert the sample CSV into ``requests``; idempotent.

    Returns the number of rows actually inserted. Existing references are
    skipped with ``INSERT OR IGNORE``, so running this repeatedly is safe.
    """
    import csv

    if not Path(csv_path).exists():
        return 0
    if request_counts(db_path)["total"] > 0:
        return 0

    with open(csv_path, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))

    inserted = 0
    with connection(db_path) as conn:
        for row in rows:
            triage = triage_request(
                service_type=row["service_type"],
                crisis_flag=row["crisis_flag"] == "1",
                graduating=row["graduating"] == "1",
                days_to_deadline=int(row["days_to_deadline"]),
            )
            cursor = conn.execute(
                """
                INSERT OR IGNORE INTO requests (
                    reference, queue_no, user_id, student_id, student_name, program,
                    year_level, service_type, concern, crisis_flag, graduating,
                    days_to_deadline, priority_level, priority_label, triage_lane,
                    triage_path, status, counselor, scheduled_date, scheduled_time,
                    created_at, updated_at
                ) VALUES (?, ?, NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    row["reference"],
                    row["queue_no"],
                    row["student_id"],
                    row["student_name"],
                    row["program"],
                    row["year_level"],
                    row["service_type"],
                    row["concern"],
                    int(row["crisis_flag"]),
                    int(row["graduating"]),
                    int(row["days_to_deadline"]),
                    triage.priority_level,
                    triage.priority_label,
                    triage.lane,
                    json.dumps(triage.path, ensure_ascii=False),
                    row["status"],
                    row.get("counselor", ""),
                    row.get("scheduled_date", ""),
                    row.get("scheduled_time", ""),
                    row["created_at"],
                    row["created_at"],
                ),
            )
            inserted += int(cursor.rowcount)
    return inserted


def link_sample_to_student(email: str, count: int = 8, db_path: str = DB_PATH) -> int:
    """Give the demo student a few sample requests so their view is not empty."""
    student = get_user_by_email(email, db_path=db_path)
    if student is None:
        return 0
    with connection(db_path) as conn:
        rows = conn.execute(
            "SELECT reference FROM requests WHERE user_id IS NULL ORDER BY id LIMIT ?",
            (count,),
        ).fetchall()
        references = [row["reference"] for row in rows]
        if not references:
            return 0
        conn.execute(
            "UPDATE requests SET user_id = ? WHERE reference IN (%s)"
            % ",".join("?" * len(references)),
            [student["id"]] + references,
        )
    for reference in references:
        record = get_request(reference, db_path=db_path)
        if record is None:
            continue
        insert_notification(
            user_id=student["id"],
            request_id=record["id"],
            reference=reference,
            title=f"Request received — {reference}",
            message=(
                f"Queue number {record['queue_no']}. "
                f"Triaged as {record['priority_label']}."
            ),
            db_path=db_path,
        )
    return len(references)
