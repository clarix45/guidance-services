# Student Guidance Services Management System

A web system for a school **Guidance Office**: students file counseling, referral, and
document requests; the office triages them automatically, serves urgent cases first, and
every status change reaches the student as a live notification.

Built for the **DSA Semestral Output** (BSIS, AY 2025–2026). Every core data structure and
algorithm is implemented from scratch in `dsa_core.py` and `decision_tree.py` — no
`heapq`, no `bisect`, no `list.sort`, no `collections.deque` in the graded path.

---

## 1. The problem

A guidance office typically works from a logbook and a shared spreadsheet. Three things
break at scale:

1. **No triage.** A safety concern and a routine good-moral request sit in the same list,
   so the urgent case waits behind clerical work.
2. **No single lookup.** Finding one request means scanning pages, and the same student's
   record is split across the logbook, the certificate log, and the referral folder.
3. **No visibility.** Students walk to the office to ask "kumusta na po request ko?" because
   nothing tells them the status changed.

At 500–1,000 requests per semester, the logbook scan and the unordered list both show up
as measurable delay.

## 2. What the system does

| Role | Can do |
|---|---|
| **Student** | Create an account, submit a request, see the queue number, follow its status, and receive notifications |
| **Counselor** | Work the queue (`Call next`), move a request through its lifecycle, schedule, complete, cancel, reopen |
| **Admin** | Everything a counselor can do, plus the activity log and the live DSA benchmark |

Requests move through one state machine:

```
New ──call next──▶ In Review ──schedule──▶ Scheduled ──complete──▶ Completed
 │                    │                        │
 └──────cancel────────┴────cancel──────────────┘──▶ Cancelled ──reopen──▶ New
```

### The console

One role-aware console replaces the old single page:

* **Sidebar + breadcrumb** — Overview, New request, Requests, and (for staff) Casework,
  Queue, Insights, Activity, plus the kiosk, status page, and lobby monitor. Students get
  My records and certificate verification.
* **Overview** — clickable KPI cards, a 14-day request trend, a priority donut, service
  demand bars, latest requests, and office status. Every number opens the exact rows
  behind it.
* **Request drawer** — click any row for the status stepper, triage path, full timeline
  (audit + notifications), and the allowed next actions. `Esc` closes it.
* **Command palette** — `Ctrl/Cmd + K` searches pages and requests by reference, name, or
  student ID.
* **Insights** — service demand, average time to serve, hash-table stats, and the live
  benchmark chart.
* **Lobby monitor** — `/monitor` shows the queue number being served and the next five,
  with no student names, refreshing every three seconds.
* **Casework** — a confidential file per request: private/team/supervisor notes, risk
  assessment and safety plan, referral closure, mandated-reporting checklist, payments,
  certificates, and the exact list of gates still blocking closure.
* **Money and documents** — fee schedule, cashier reconciliation, refunds and waivers,
  certificate issue with a serial, public verification, and revocation.
* **Scheduling** — group sessions with a waitlist, room double-booking detection,
  recurring series, and a walk-in kiosk that prints a queue number without a login.
* **People** — a scoped guardian portal (appointments and released documents only),
  student profile with emergency contacts and pickup rights, minor consent + assent,
  and a per-counselor caseload ceiling.
* **Trust** — access log of every sensitive read, consent to release information,
  privacy centre with a dated impact assessment, system status page, breach runbook
  with an incident log, security headers, and a design-system page.
* **Bilingual interface** — English and Filipino labels, a one-click switch, and the
  choice remembered per account; domain statuses stay identical everywhere.
* **Office settings** — brand name, office hours, support email, SLA target, and per-service
  fees, editable by an admin without a deploy.
* **Integrations** — scoped API keys, a versioned read/write API, and HMAC-signed
  webhooks with retries, plus an admin delivery log.
* **Installable shell** — a web app manifest and a service worker that caches the shell
  only, with an offline banner; API responses are never cached.
* **Admin tools** — create accounts, change a role, assign a campus, mint a reset
  link, deactivate an account, and issue certificates in a previewed batch.
* **Delivery and approvals** — an email/SMS outbox with retries and a dry-run mode,
  supervisor approvals for priority overrides and fee waivers, and a staff calendar of
  appointments, groups, rooms, and recurring sessions.
* **Account security** — forgot/reset password with one-time hashed tokens, email
  verification, TOTP two-factor for staff, login lockout, CSRF protection for browser
  posts, an idle-session timeout, and a Settings view to change the password.
* **Polish** — dark mode, toasts, skeleton loaders, empty states, print stylesheet, and a
  mobile layout that turns tables into labelled cards.

### Student self-registration

`/signup` creates a student account end to end. The server enforces every rule:

* school email format, unique across accounts;
* student ID in `2025-0001` form and unique across accounts;
* program and year level from the school's real lists;
* password ≥ 8 characters with at least one letter and one number;
* `role` is hard-coded to `student` on the server, so a crafted request cannot
  register an admin;
* a 10-attempts-per-10-minutes guard per address returns `429`, not a slow queue.

A successful sign-up signs the student in immediately, writes an audit row
(`SIGNUP`), and sends a welcome notification.

## 3. Data structures and algorithms (the graded core)

| # | Structure / algorithm | Where it is used | Why not the naive option |
|---|---|---|---|
| 1 | **Singly linked FIFO queue** | Routine intake lane | `list.pop(0)` is O(n) per dequeue; the linked queue is O(1) |
| 2 | **Hash table with separate chaining + resize at load factor 0.75** | Lookup by reference, queue number, or student ID | Linear scan is O(n) per search; the hash is O(1) average |
| 3 | **Array-backed binary min-heap** | Priority lane for urgent/elevated requests | Keeping a sorted list costs O(n) per insert; the heap is O(log n) |
| 4 | **Merge sort (stable, top-down)** | Every ordered listing and the service breakdown | Stability keeps same-day requests in arrival order; O(n log n) guaranteed |
| 5 | **Binary search** | Lookup over a sorted key list | O(log n) instead of O(n) |
| 6 | **Rule-based decision tree** | Automatic triage with an explainable path | Random or form-chosen priority is unauditable and easy to game |

**Complexity summary**

| Operation | Time | Space |
|---|---|---|
| `FIFOQueue.enqueue` / `dequeue` | O(1) | O(1) per node |
| `HashTable.insert` / `get` / `delete` | O(1) average, O(n) worst | O(n) |
| `BinaryMinHeap.push` / `pop` | O(log n) | O(n) |
| `merge_sort` | O(n log n) | O(n) |
| `binary_search` | O(log n) | O(1) |
| Triage decision tree | O(depth) ≤ O(k) features | O(1) |

## 4. Quick start

```bash
git clone <repository-url>
cd guidance_services

python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python app.py
```

Open <http://127.0.0.1:5000>. The database file `guidance.db` is created and seeded on
first start.

Environment variables:

| Variable | Default | Meaning |
|---|---|---|
| `GUIDANCE_DB` | `guidance.db` | SQLite path (tests use a throwaway file) |
| `GUIDANCE_HOST` | `127.0.0.1` | Bind address — set `0.0.0.0` for phone/LAN access |
| `GUIDANCE_PORT` | `5000` | Port |
| `FLASK_SECRET_KEY` | dev value | Session signing key — set a real value in production |
| `GUIDANCE_STAFF_CODE` | `2026` | Shared office code required at staff sign-in |
| `GUIDANCE_CSP` | `report-only` | Set to `enforce` to block inline scripts |
| `GUIDANCE_ALLOW_SANDBOX` | unset | Set to `1` to allow the admin sandbox reset |
| `GUIDANCE_SSO_SECRET` | unset | Enables the signed-assertion staff SSO bridge |
| `GUIDANCE_LOGIN_MAX` | `5` | Failed attempts before a lockout |
| `GUIDANCE_LOCK_MINUTES` | `15` | Lockout length |
| `GUIDANCE_IDLE_MINUTES` | `60` | Idle-session timeout (0 turns it off) |
| `GUIDANCE_DEMO_TOKENS` | unset | Set to `1` to show reset/verify links in the API response |
| `GUIDANCE_OUTBOX_DRY_RUN` | unset | Set to `1` to record deliveries without a provider |
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASSWORD` / `SMTP_FROM` | unset | Email provider |
| `GUIDANCE_SMS_WEBHOOK` / `GUIDANCE_SMS_TOKEN` | unset | SMS provider webhook |

### Demo accounts

| Role | Email (or short name) | Password | Access code |
|---|---|---|---|
| Student | `student@guidance.edu` or `student` | `student123` | — |
| Counselor | `counselor@guidance.edu` or `counselor` | `counselor123` | `2026` |
| Admin | `admin@guidance.edu` or `admin` | `admin123` | `2026` |
| Guardian (demo) | `guardian@guidance.edu` or `guardian` | `guardian123` | — |

Staff accounts (counselor and admin) need the four-digit office access code on top of the
password. The code field appears on the sign-in page as soon as a staff email or the short
name is typed, and it is hidden for students. Override it with `GUIDANCE_STAFF_CODE`.

## 5. Tests

```bash
python tests/test_dsa_core.py        # 36  data structure + algorithm checks
python tests/test_decision_tree.py   # 13  triage checks
python tests/test_api.py             # 41  endpoint, role, sign-up, staff-code, dashboard checks
python tests/test_casework.py        # 28  notes, risk, consent, fees, scheduling, ops checks
python tests/test_accounts.py        # 16  profile, guardian, minor, caseload, reissue, SSO, incidents
python tests/test_authx.py           # 14  reset, verification, 2FA, lockout, CSRF, idle
python tests/test_comms.py           # 14  outbox, approvals, calendar
python tests/test_admin_bulk.py      #  9  account management, bulk certificates
python tests/test_integrations.py    # 13  API keys, v1 scopes, webhooks, signatures
python tests/test_i18n.py            #  8  bilingual labels, branding, fees, validation
python tests/test_flows.py           #  6  full lifecycle checks
python tools/smoke.py                # 54  live HTTP checks, prints every status code
python tools/dependency_scan.py      # vulnerable pins + committed secrets
python tools/restore_drill.py        # restore the backup and measure the RTO
python tools/synthetic_monitor.py --self-test   # the critical flow over real HTTP
```

All suites run against a **throwaway SQLite database** (`GUIDANCE_DB`), never the real file.
Last recorded run: **198 unit/integration tests + 77 smoke checks, 0 failures**; the restore
drill, dependency scan, synthetic monitor, and staging anonymizer all report `PASS`.

### Proof before release

```bash
python tools/dependency_scan.py                 # RESULT: PASS
python tools/restore_drill.py                   # RESULT: PASS, measured RTO
python tools/synthetic_monitor.py --self-test   # 7/7 steps, RESULT: PASS
python tools/stage_anonymize.py                 # redacted staging copy + manifest
python tools/send_outbox.py                     # deliver queued email/SMS
python tools/a11y_check.py                      # static accessibility audit
python tools/pwa_check.py                       # manifest and cache-scope check
python tools/load_test.py                       # concurrent read load test
# CI: ci/quality.yml (move to .github/workflows/ when the token has workflow scope)
```

## 6. Sample dataset

`data/sample_requests_500.csv` and `data/sample_requests_500.json` hold 500 realistic
requests generated with a fixed seed (7). Priority is assigned by the real triage tree, not
by a random number, so the dataset demonstrates the decision logic.

```bash
python tools/generate_dataset.py     # regenerates both files deterministically
python tools/load_dataset.py         # loads the 500 rows into guidance.db (idempotent)
python tools/benchmark.py            # reproduces the lookup table in the docs
```

`load_dataset.py` uses `INSERT OR IGNORE`, so running it twice adds nothing and never
overwrites a record created through the UI.

## 7. Project layout

```
guidance_services/
├── app.py                  Flask app: pages, API, queue, benchmark, sign-up, library
├── database.py             SQLite schema, users, requests, notifications, audit
├── dsa_core.py             FIFO queue, hash table, min-heap, merge sort, binary search
├── decision_tree.py        Explainable triage tree
├── templates/
│   ├── login.html          Sign-in + public notices + boot screen
│   ├── signup.html         Student self-registration
│   └── index.html          Student and staff consoles
├── static/
│   ├── logo.svg            Brand mark
│   ├── boot.js             Loading screen controller (bounded, never traps the user)
│   ├── app.js              Request/queue UI controller (loading / empty / error states)
│   └── style.css           Royal-blue design system
├── tests/                  DSA, triage, API, and flow suites
├── tools/
│   ├── generate_dataset.py 500-record generator (seed 7)
│   ├── load_dataset.py     Idempotent dataset loader
│   ├── smoke.py            Live end-to-end HTTP check
│   └── build_pdf.py        Renders the docs to PDF
├── data/                   Sample dataset (CSV + JSON)
└── docs/                   Technical documentation, user manual, slides, demo script
```

## 8. Deliverables (rubric §5.3)

| # | Deliverable | File |
|---|---|---|
| 1 | Source code repository + README | this file |
| 2 | Technical documentation (8–15 pp) | `docs/TECHNICAL_DOCUMENTATION.pdf` |
| 3 | User manual | `docs/USER_MANUAL.pdf` |
| 4 | Demo video (5–10 min) | script: `docs/DEMO_SCRIPT.md` |
| 5 | Presentation slides (10–15) | `docs/PRESENTATION_SLIDES.pdf` |
| — | Honest capability status (34 items) | `docs/IMPLEMENTATION_STATUS.md` |
| — | Submission links sheet (GitHub + Vercel) | `docs/SUBMISSION_LINKS.pdf` |
| — | Project proposal | `docs/PROPOSAL.pdf` |
| — | Quick operational guide (3 pp, example style) | `docs/USER_MANUAL_QUICK.pdf` |
| — | Final oral defense deck (12 slides) | `docs/FINAL_ORAL_DEFENSE.pdf` |
| 6 | Sample dataset | `data/sample_requests_500.csv` / `.json` |

## 9. Measured performance

`GET /api/benchmark` (or the **Run DSA benchmark** button) times three lookup strategies
over the live records with `time.process_time()`:

```
hash lookup      ~10 µs per probe
binary search    ~14 µs per probe   (n = 500)
linear scan      ~87 µs per probe   (n = 500)
speedup          ~8.5×
```

The gap grows with n, which is the point: the hash table stays flat while the scan grows
linearly. Numbers and methodology are in the technical documentation.

## 10. Limitations

- Notifications are in-app only; email/SMS delivery is out of scope.
- The triage tree is hand-authored policy, not a trained model.
- No file uploads for supporting documents.
- Single-office deployment; no multi-campus tenancy.

## 11. Academic integrity disclosure

This project was built with AI assistance for scaffolding, UI polish, and documentation
drafting. The core data structures and algorithms live in `dsa_core.py` and
`decision_tree.py` and must be understood and defended by the team; the guidelines allow AI
for assistance but not wholesale generation of core DSA logic. Every member should be able
to trace each operation by hand before the defense.
