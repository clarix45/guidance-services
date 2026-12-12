# Sample Dataset

`sample_requests_500.csv` and `sample_requests_500.json` contain the same 500 guidance
requests. They are generated deterministically with **seed 7** by
`tools/generate_dataset.py`, so regenerating reproduces the exact files.

## Why this data is realistic

- **Priority is not random.** Every record's `priority_level`, `priority_label`, and
  `triage_lane` come from the same `TRIAGE_TREE` the application uses. The dataset therefore
  demonstrates the decision logic rather than merely describing it.
- **Statuses follow a plausible pipeline.** A completed request has a counselor and a
  schedule; a cancelled one has neither; a new one has no schedule.
- **Services are weighted like a real office**: good moral certificates dominate, referrals
  are the rarest.
- **Dates span one semester** (June–August 2025).

## Columns

| Column | Meaning |
|---|---|
| `reference` | Unique request reference, `GR-2025-0001` |
| `queue_no` | Queue number shown to the student, `G-0001` |
| `student_id` | School student ID |
| `student_name` | `Last, First` |
| `program`, `year_level` | Academic details |
| `service_type` | One of the seven guidance services |
| `concern` | One-sentence purpose |
| `crisis_flag`, `graduating` | Inputs to triage (`0`/`1`) |
| `days_to_deadline` | Days until the student needs the result |
| `priority_level`, `priority_label`, `triage_lane` | Triage output |
| `status` | `New`, `In Review`, `Scheduled`, `Completed`, `Cancelled` |
| `counselor`, `scheduled_date`, `scheduled_time` | Staff decisions |
| `created_at` | Filing timestamp |

## Distribution

| Status | Count | | Priority | Count |
|---|---|---|---|---|
| New | 116 | | Urgent | 7 |
| In Review | 77 | | Elevated | 177 |
| Scheduled | 91 | | Routine | 316 |
| Completed | 168 | | | |
| Cancelled | 48 | | | |

`benchmark_results.json` holds the lookup timings quoted in the technical documentation, so
the numbers in the paper can be checked against the file.
