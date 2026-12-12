#!/usr/bin/env python3
"""Load the 500-record sample dataset into the application database.

Safe to run more than once: existing references are skipped (INSERT OR IGNORE),
so it never duplicates or overwrites real records.

    python tools/load_dataset.py                 # into guidance.db
    GUIDANCE_DB=/tmp/demo.db python tools/load_dataset.py
"""
from __future__ import annotations

import csv
import json
import os
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import database as db  # noqa: E402
from decision_tree import triage_request  # noqa: E402

CSV_PATH = ROOT / "data" / "sample_requests_500.csv"


def main() -> int:
    if not CSV_PATH.exists():
        print(f"missing {CSV_PATH}; run tools/generate_dataset.py first")
        return 1

    db.initialize()

    inserted = 0
    skipped = 0
    with CSV_PATH.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))

    with db.connection() as conn:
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
            if cursor.rowcount:
                inserted += 1
            else:
                skipped += 1

    counts = db.request_counts()
    print(f"database: {os.environ.get('GUIDANCE_DB', db.DB_PATH)}")
    print(f"inserted {inserted}, skipped {skipped} (already present)")
    print(f"total requests now: {counts['total']}")
    print(
        "  waiting (New): {New}, urgent: {p1}, elevated: {p2}, routine: {p3}".format(
            **{
                "New": counts.get("New", 0),
                "p1": counts.get("priority_1", 0),
                "p2": counts.get("priority_2", 0),
                "p3": counts.get("priority_3", 0),
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
