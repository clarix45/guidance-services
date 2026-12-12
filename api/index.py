"""Vercel serverless entry point for the Guidance Services system.

The whole application lives in ``app.py``; this module only adapts it to
Vercel's Python runtime and prepares a writable demo database.

Vercel mounts the project read-only except for ``/tmp``, so the SQLite file
lives there. On a cold start the schema is created and the 500-record sample
dataset is loaded, which means the public demo URL always opens with data.

Note: writes made through the demo URL survive while the function instance is
warm. A cold start resets them to the sample dataset. That is a demo
limitation, documented in the README; durable deployment needs a hosted
database.
"""

import csv
import json
import os
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

# Must be set before app/database are imported: the path is read at import time.
os.environ.setdefault("GUIDANCE_DB", "/tmp/guidance.db")
os.environ.setdefault("FLASK_SECRET_KEY", "guidance-demo-secret-2026")

import database as db  # noqa: E402
from decision_tree import triage_request  # noqa: E402

SEED_CSV = os.path.join(REPO_ROOT, "data", "sample_requests_500.csv")


def seed_demo_data() -> None:
    """Create the schema and load the sample dataset once per instance."""
    db.initialize()
    if db.request_counts()["total"] > 0 or not os.path.exists(SEED_CSV):
        return

    with open(SEED_CSV, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))

    with db.connection() as conn:
        for row in rows:
            triage = triage_request(
                service_type=row["service_type"],
                crisis_flag=row["crisis_flag"] == "1",
                graduating=row["graduating"] == "1",
                days_to_deadline=int(row["days_to_deadline"]),
            )
            conn.execute(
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


seed_demo_data()

from app import app  # noqa: E402  (Flask WSGI app; Vercel detects `app`)
