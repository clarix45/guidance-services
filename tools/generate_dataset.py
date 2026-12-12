#!/usr/bin/env python3
"""Generate the 500-record sample dataset for the Guidance Services system.

Deterministic (seed 7) so the documentation, tests, and demo video all describe
the same data. Priority comes from the same triage tree the app uses, not from a
random number, so the dataset is honest about the decision logic.

Outputs:
    data/sample_requests_500.csv
    data/sample_requests_500.json

Run from the project root:

    python tools/generate_dataset.py
"""
from __future__ import annotations

import csv
import json
import random
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from decision_tree import SERVICE_TYPES, triage_request  # noqa: E402

DATA_DIR = ROOT / "data"
COUNT = 500
SEED = 7

FIRST_NAMES = [
    "Juan", "Maria", "Jose", "Ana", "Mark", "Angel", "Carlo", "Liza", "Paolo",
    "Mika", "Rafael", "Joy", "Daniel", "Bea", "Joshua", "Nicole", "Miguel",
    "Sofia", "Gabriel", "Trisha", "Kevin", "Alyssa", "Jerome", "Camille",
    "Christian", "Erika", "Paul", "Hannah", "Lorenzo", "Dianne", "Francis",
    "Mae", "Rico", "Kaye", "Adrian", "Jasmine", "Nathan", "Rhea", "Vincent",
    "Chloe", "Emmanuel", "Patricia", "Alvin", "Kristine",
]
LAST_NAMES = [
    "Dela Cruz", "Santos", "Reyes", "Garcia", "Mendoza", "Bautista", "Cruz",
    "Villanueva", "Ramos", "Aquino", "Navarro", "Castillo", "Torres", "Flores",
    "Gonzales", "Rivera", "Domingo", "Salazar", "Mercado", "Padilla",
    "Rosales", "Vargas", "Valdez", "Cortez", "Ignacio", "Manalo", "Pascual",
]

PROGRAMS = ["BSIS", "BSCS", "BSBA", "BSA", "BSED", "BEED", "BSCRIM", "BSHM"]
YEAR_LEVELS = ["1st Year", "2nd Year", "3rd Year", "4th Year"]
COUNSELORS = ["Ms. Elena Cruz", "Mr. Paolo Reyes", "Ms. Grace Lim"]

SERVICE_WEIGHTS = [
    ("Good Moral Certificate", 0.30),
    ("Certificate of Enrollment", 0.18),
    ("Counseling Appointment", 0.18),
    ("Absence Excuse", 0.12),
    ("Referral to Specialist", 0.10),
    ("Scholarship Endorsement", 0.09),
    ("Other Guidance Service", 0.03),
]

STATUS_WEIGHTS = [
    ("New", 0.22),
    ("In Review", 0.12),
    ("Scheduled", 0.20),
    ("Completed", 0.36),
    ("Cancelled", 0.10),
]

CONCERNS = {
    "Good Moral Certificate": "Needed for scholarship / transfer requirements.",
    "Certificate of Enrollment": "Requested by an employer for internship requirements.",
    "Counseling Appointment": "Would like to talk about academic stress and time management.",
    "Absence Excuse": "Missed class due to a medical appointment and needs an excuse slip.",
    "Referral to Specialist": "Requesting a referral for specialist support.",
    "Scholarship Endorsement": "Scholarship renewal requires a guidance endorsement.",
    "Other Guidance Service": "General inquiry about guidance office services.",
}


def weighted(rng: random.Random, choices):
    names, weights = zip(*choices)
    return rng.choices(names, weights=weights, k=1)[0]


def main() -> None:
    rng = random.Random(SEED)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    base = date(2025, 6, 2)
    rows = []

    for index in range(1, COUNT + 1):
        first = rng.choice(FIRST_NAMES)
        last = rng.choice(LAST_NAMES)
        service = weighted(rng, SERVICE_WEIGHTS)
        graduating = rng.random() < 0.25
        crisis = rng.random() < 0.02
        days = rng.choice([0, 1, 2, 3, 5, 7, 10, 14, 21, 30, 45])
        status = weighted(rng, STATUS_WEIGHTS)

        triage = triage_request(
            service_type=service,
            crisis_flag=crisis,
            graduating=graduating,
            days_to_deadline=days,
        )

        created = datetime.combine(base, datetime.min.time()) + timedelta(
            days=rng.randint(0, 89),
            minutes=rng.randint(0, 9 * 60),
        )

        scheduled_date = ""
        scheduled_time = ""
        if status in ("Scheduled", "Completed"):
            scheduled = created + timedelta(days=rng.randint(1, 10))
            scheduled_date = scheduled.strftime("%Y-%m-%d")
            scheduled_time = rng.choice(["09:00 AM", "10:30 AM", "1:30 PM", "3:00 PM"])

        counselor = ""
        if status in ("In Review", "Scheduled", "Completed"):
            counselor = rng.choice(COUNSELORS)

        rows.append(
            {
                "reference": f"GR-2025-{index:04d}",
                "queue_no": f"G-{index:04d}",
                "student_id": f"2025-{index:04d}",
                "student_name": f"{last}, {first}",
                "program": rng.choice(PROGRAMS),
                "year_level": rng.choice(YEAR_LEVELS),
                "service_type": service,
                "concern": CONCERNS[service],
                "crisis_flag": int(crisis),
                "graduating": int(graduating),
                "days_to_deadline": days,
                "priority_level": triage.priority_level,
                "priority_label": triage.priority_label,
                "triage_lane": triage.lane,
                "status": status,
                "counselor": counselor,
                "scheduled_date": scheduled_date,
                "scheduled_time": scheduled_time,
                "created_at": created.strftime("%Y-%m-%d %H:%M:%S"),
            }
        )

    csv_path = DATA_DIR / "sample_requests_500.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    summary = {
        "status": {},
        "priority": {},
        "service": {},
    }
    for row in rows:
        summary["status"][row["status"]] = summary["status"].get(row["status"], 0) + 1
        summary["priority"][row["priority_label"]] = summary["priority"].get(row["priority_label"], 0) + 1
        summary["service"][row["service_type"]] = summary["service"].get(row["service_type"], 0) + 1

    json_path = DATA_DIR / "sample_requests_500.json"
    with json_path.open("w", encoding="utf-8") as handle:
        json.dump(
            {
                "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "seed": SEED,
                "count": len(rows),
                "summary": summary,
                "records": rows,
            },
            handle,
            indent=2,
            ensure_ascii=False,
        )

    print(f"wrote {len(rows)} records")
    print(f"  {csv_path} ({csv_path.stat().st_size:,} bytes)")
    print(f"  {json_path} ({json_path.stat().st_size:,} bytes)")
    print(f"  priority: {summary['priority']}")
    print(f"  status:   {summary['status']}")
    print(f"  waiting:  {summary['status'].get('New', 0)} new, "
          f"{summary['priority'].get('Urgent', 0)} urgent overall")


if __name__ == "__main__":
    main()
