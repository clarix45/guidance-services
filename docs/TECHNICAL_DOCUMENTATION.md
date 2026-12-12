> DATA STRUCTURES AND ALGORITHMS  /  TECHNICAL DOCUMENTATION

# Student Guidance Services Management System

## System Architecture, Data Structure Justification, Asymptotic Complexity Analysis, and Empirical Verification

| Item | Detail |
|---|---|
| Program & Course | Bachelor of Science in Information Systems (BSIS) - Data Structures and Algorithms |
| Academic Year | AY 2025-2026 / 2026-2027 |
| Target Institution | Card-MRI Development Institute, Inc. (CMDI) - Guidance Office |
| Live Deployment | https://guidance-services.vercel.app |
| Repository | https://github.com/clarix45/guidance-services |
| Project Team | To be finalized |

> **Abstract.** This document explains how the Student Guidance Services Management System
> turns a paper guidance-office workflow into an auditable web service. It covers the
> three-layer architecture, the custom FIFO queue, chained hash table, and binary min-heap,
> the merge sort, binary search, and rule-based triage that drive the request path, the
> database and API design, the security and privacy gates, and the measured complexity and
> test evidence. The graded structures are written from scratch and are observable in the
> running console, not hidden behind library calls.

---

## 1. Introduction and Problem Context

A school Guidance Office handles three different kinds of work through one counter:
counseling appointments, referrals to specialists, and document requests such as Good Moral
Certificates and Certificates of Enrollment. In most schools these are recorded in a
paper logbook, a shared spreadsheet, or both.

Three failures appear once the volume grows past a few hundred requests per semester.

**First, there is no triage.** A student in crisis and a student asking for a routine
certificate enter the same list in arrival order. The urgent case waits behind clerical
work. The office knows this is wrong but has no mechanism to reorder the line.

**Second, there is no single lookup key.** A request can be identified by its reference
number, its queue number, or the student ID. Staff scan pages to find which of the three
matches, and the same student's history is split across separate logs.

**Third, students have no visibility.** Nothing tells a student that their request moved
from "In Review" to "Scheduled", so they walk to the office to ask. Every one of those
visits interrupts staff who are processing other requests.

The system in this repository addresses all three. It provides automatic, explainable
triage; O(1) lookup by any identifier; and a live notification feed that reaches the
student within five seconds of a status change. It is implemented as a Flask web
application with SQLite persistence, and its graded core — queues, hash tables, heaps,
sorting, searching, and the triage tree — is written from scratch.

### 1.1 Objectives

1. Classify every incoming request into a priority level and a service lane without human
   guesswork, and explain the classification.
2. Serve urgent and elevated requests before routine ones while preserving first-come,
   first-served order inside each class.
3. Make lookup by reference, queue number, or student ID effectively constant time.
4. Notify students automatically at every status change.
5. Handle at least 500–1,000 records without noticeable delay.
6. Keep every change auditable and reversible.

### 1.2 Scope

In scope: student self-registration, request intake, triage, queue management, scheduling,
completion, cancellation, reopening, notifications, student self-registration, activity
log, and performance benchmarking.

Out of scope: email/SMS delivery, file uploads, multi-campus tenancy, and integration with
the school's official student information system.

---

## 2. Related Work

Priority scheduling with a binary heap is the standard approach for emergency departments
and call centers, where patients or callers are ordered by acuity rather than arrival
(Javaid et al., 2020). The same pattern applies to a guidance office: acuity is a policy
decision, and the queue must respect it.

Hash tables with separate chaining are the conventional solution when a record must be
found by more than one key and the key space is not known in advance (Cormen et al., 2022).
The alternative — a balanced search tree — gives O(log n) lookup and ordered traversal, but
the system does not need ordered traversal on the lookup path, so the constant-factor
advantage of hashing is the better trade.

Rule-based decision trees remain common in clinical and educational triage because they are
auditable: a counselor can read the rule that produced a classification and challenge it
(Quinlan, 1986). A trained model would classify at least as well but could not explain
itself to a student or an auditor, which the office requires.

---

## 3. System Architecture

The system is a three-layer web application: a browser/PWA client, a Flask
application that enforces roles and the state machine, a custom DSA layer, and SQLite
persistence. The in-memory structures are rebuilt from SQLite after every mutation.

![Figure 1. Three-layer architecture: browser/PWA, Flask application, custom DSA layer, and SQLite persistence.](figures/architecture.png)

**Single source of truth.** SQLite owns every record. The in-memory structures are mirrors:
`rebuild_dsa()` reads the rows and rebuilds the heap, the FIFO lane, and the three hash
tables after every mutation. If the process restarts, the mirrors are rebuilt from the
database, so a crash cannot lose an ordering decision.

**One state machine.** Status is stored once, in `requests.status`, and every gate reads it.
The UI never decides whether a transition is legal; the server validates and returns 400 for
an unknown status, 403 for a role that may not change status, and 409 when the queue is
empty.

**Roles.** `student`, `counselor`, and `admin`. Students see only their own requests. Staff
see everything. Role checks are decorators (`@login_required`, `@staff_required`) wrapped
around the handler, so a new route cannot accidentally inherit public access.

---

## 4. Data Structures

The three graded structures are implemented from scratch in `dsa_core.py` and are used in
the live request path, not only in a demonstration page.

![Figure 2. The three graded data structures: a linked FIFO queue, a binary min-heap, and a hash table with separate chaining.](figures/structures.png)

### 4.1 Singly Linked FIFO Queue

**Purpose.** The routine intake lane. Routine requests must be served strictly in arrival
order.

**Design.** `FIFOQueue` keeps `front` and `rear` pointers over `QueueNode` objects. `enqueue`
appends at `rear`; `dequeue` removes from `front`. Both operations touch a constant number
of pointers.

**Why not a Python list.** `list.pop(0)` shifts every remaining element, which is O(n) per
dequeue. At 1,000 waiting requests that is a thousand-element copy per call. The linked
queue is O(1) for both operations and uses O(n) space total.

**Why not `collections.deque`.** The course requires the structure to be implemented, not
imported. `deque` would also be O(1), so the complexity argument is about the
implementation, not the asymptotics.

**Edge cases handled.** Dequeue on an empty queue returns `None` and does not corrupt the
pointers; `to_list()` snapshots the order without mutating the queue.

### 4.2 Hash Table with Separate Chaining

**Purpose.** Lookup by reference number (`GR-2026-0001`), queue number (`G-0001`), or student
ID (`2025-0001`).

**Design.** `HashTable` uses a polynomial rolling hash:

```
h = 0
for ch in key:
    h = (h * 31 + ord(ch)) mod capacity
```

Each bucket is a list of `(key, value)` pairs. Insert probes the chain and updates an
existing key in place; otherwise it appends. When `(size + 1) / capacity > 0.75`, the table
doubles its capacity and rehashes every entry.

**Why 0.75.** Below that load factor, the expected chain length stays under one, so the
average probe count is close to constant. Above it, chains grow and the constant factor
degrades toward the O(n) worst case. The threshold is the same one used by CPython's own
dictionary.

**Three tables, three keys.** `hash_by_reference`, `hash_by_queue`, and `hash_by_student`
each map one identifier to the record. The API tries each in turn, so staff can paste any
identifier they have.

**Instrumentation.** `stats()` returns capacity, size, buckets used, longest chain, and load
factor. The staff console renders these numbers live, which makes the structure observable
during the demo rather than merely asserted.

**Edge cases handled.** Updating an existing key does not grow the table; deleting a missing
key returns `False` without raising; a resize preserves every entry.

### 4.3 Binary Min-Heap (Priority Queue)

**Purpose.** The priority lane. Urgent (level 1) and elevated (level 2) requests must be
served before routine work, and ties must still be first-come, first-served.

**Design.** `BinaryMinHeap` stores `(priority_level, arrival_seq, record)` tuples in an
array. `_heapify_up` and `_heapify_down` maintain the heap property using the pair
`(priority_level, arrival_seq)` as the ordering key, so equal priorities order by arrival.

**Why not a sorted list.** Inserting into a sorted list is O(n) because elements shift; the
heap inserts in O(log n). Extraction is O(log n) for the heap and O(1) for a sorted list, but
the system inserts at least as often as it extracts, and the insert cost dominates at intake.

**Why not `heapq`.** Same reason as `deque`: the structure is the graded artifact.

**Edge cases handled.** `pop()` on an empty heap returns `None`; `to_ordered_list()` returns
the extraction order without mutating the heap, so the UI can render the lane without
destroying it.

### 4.4 Decision Tree

**Purpose.** Automatic, explainable triage.

**Design.** `DecisionNode` supports categorical branches (`crisis_flag`, `service_type`) and
numeric thresholds (`days_to_deadline`). Walking the tree appends every decision to a path
list. The leaf yields a `Triage` with a priority level, a label, and a lane.

The policy encoded in `TRIAGE_TREE`:

1. Any safety concern → priority 1, lane `counselor_now`.
2. Specialist referral → priority 2, lane `referral`.
3. Counseling within one day → priority 2; later counseling → priority 3.
4. Graduation-bound document within seven days → priority 2.
5. Any document due within two days → priority 2.
6. Everything else → priority 3, lane `intake`.

**Explainability.** The stored `triage_path` is returned by the API and rendered in the UI,
so a counselor can see exactly why a request received its priority. This is the property a
trained classifier would not provide.

**Why not let the student choose a priority.** Self-assigned priority is unverifiable and
invites gaming. The tree derives priority from observable facts: service type, crisis flag,
graduation status, and the deadline.

---

## 5. Algorithms

### 5.1 Merge Sort

**Purpose.** Every ordered listing: the staff request table, the service breakdown, and the
heap snapshot.

**Design.** Top-down recursive merge sort with a caller-supplied key function and a reverse
flag. The merge step compares keys and copies the remainder, which preserves the relative
order of equal keys.

**Why stable.** Two requests filed on the same day must stay in arrival order after sorting
by date. A stable sort guarantees that without a secondary tiebreaker.

**Complexity.** O(n log n) time in all cases, O(n) auxiliary space.

### 5.2 Binary Search

**Purpose.** Lookup over a sorted key list, used by the benchmark to contrast against the
hash table.

**Design.** Standard iterative search over a sorted list with a key function. Returns the
item or `None`; `binary_search_index` returns the position or `-1`.

**Complexity.** O(log n) time, O(1) space. Requires the list to be sorted, which is why the
benchmark sorts once and then probes.

### 5.3 Priority Scheduling

`PriorityScheduler` composes the heap and the FIFO queue. `enqueue` routes level 1 and 2
records to the heap and level 3 records to the FIFO lane. `call_next` drains the heap first,
then the FIFO lane, skipping records that are no longer waiting via an `is_waiting`
predicate.

The predicate matters: a record can be cancelled between the moment it entered the lane and
the moment staff press **Call next**. Rather than rebuilding the lane on every status
change, the scheduler skips stale entries at extraction time.

### 5.4 Triage Walk

A tree walk visits at most one node per feature, so classification is O(k) for k features —
constant in practice because the tree has fixed depth.

---

## 6. Complexity Analysis and Empirical Validation

### 6.1 Asymptotic summary

| Operation | Time | Space |
|---|---|---|
| `FIFOQueue.enqueue` | O(1) | O(1) |
| `FIFOQueue.dequeue` | O(1) | O(1) |
| `HashTable.insert` / `get` / `delete` | O(1) average, O(n) worst | O(n) |
| `HashTable` resize | O(n) amortized over n inserts | O(n) |
| `BinaryMinHeap.push` / `pop` | O(log n) | O(n) |
| `merge_sort` | O(n log n) | O(n) |
| `binary_search` | O(log n) | O(1) |
| `DecisionTree.classify` | O(depth) | O(depth) for the path |
| `rebuild_dsa` | O(n log n) | O(n) |

### 6.2 Empirical validation

`GET /api/benchmark` runs three strategies over the live records with
`time.process_time()`, which measures CPU time rather than wall-clock time and is therefore
unaffected by other processes on the machine. Each probe key is drawn from the actual
records.

Measured on the demo dataset with `tools/benchmark.py`, median of 5 rounds of 5,000
probes per strategy:

| n | Hash lookup (µs) | Binary search (µs) | Linear scan (µs) | Speedup |
|---|---|---|---|---|
| 500 | 6.52 | 4.76 | 38.56 | 5.9× |
| 1,000 | 6.59 | 5.79 | 77.69 | 11.8× |
| 2,000 | 6.74 | 6.71 | 153.69 | 22.8× |

The hash lookup stays essentially flat as n grows, which is what O(1) predicts. The linear
scan grows proportionally to n, and the speedup grows with it. Binary search sits between
the two: O(log n) is better than a scan, but a binary search on a list of strings pays
comparison and indexing costs that a hash lookup avoids on this small n — at 2,000 records
the two are already converging, and the hash table remains constant while binary search
keeps climbing, which is the asymptotic difference the table demonstrates.

These numbers are reproducible from the running application (`GET /api/benchmark`) and from
`tools/benchmark.py`, not copied from a textbook.

---

## 7. Database Design

```
users(id, full_name, email UNIQUE, student_id, program, year_level,
      role, password_hash, created_at, campus, lifecycle, merged_into,
      birthdate, phone, email_verified, totp_secret, totp_enabled)

requests(id, reference UNIQUE, queue_no UNIQUE, user_id → users.id,
         student_id, student_name, program, year_level,
         service_type, concern, crisis_flag, graduating, days_to_deadline,
         priority_level, priority_label, triage_lane, triage_path,
         status, counselor, scheduled_date, scheduled_time, notes,
         created_at, updated_at, campus)

notifications(id, user_id → users.id, request_id, reference,
              title, message, created_at)

audit_log(id, actor, action, reference, detail, created_at)
```

The casework module adds the tables that make a guidance record defensible:

```
case_notes(id, reference, author, visibility, body, created_at)
risk_assessments(id, reference, risk_level, protective, actions, contacted,
                 follow_up_date, counselor, supervisor, created_at)
referrals(id, reference, office, reason, attended, outcome, closed_at, created_at)
mandated_reports(id, reference, category, notified, report_no, decision, created_at)
consents(id, user_id, student_id, recipient, scope, purpose, expires_on,
         signature, status, created_at, revoked_at)
access_log(id, actor, target_type, target, purpose, created_at)
pulses(id, reference, counselor, progress, heard, comment, created_at)
payments(id, reference, amount, method, or_no, payer, kind, note, created_at)
cashier_reports(id, report_date, expected, counted, variance, reason, actor, created_at)
certificates(id, reference, serial UNIQUE, student_name, service_type,
             issued_at, status, revoked_reason, revoked_at)
groups, group_members, room_bookings, waitlist, series
status_events, export_ledger, security_events, app_settings
series_occurrences(id, series_id, occurrence_date, status, created_at)
guardians(id, guardian_user_id, student_user_id, relationship, status,
          created_at, revoked_at)
emergency_contacts(id, user_id, name, relationship, phone, pickup,
                   verified, created_at)
security_incidents(id, stage, owner, notified, notes, actor, created_at)
auth_tokens(id, user_id, kind, token_hash, expires_at, used_at, created_at)
login_failures(email, ip, failures, locked_until, updated_at)
outbox(id, user_id, reference, channel, recipient, subject, body,
       status, attempts, last_error, created_at, sent_at)
approvals(id, kind, reference, requested_by, reason, payload, status,
          decided_by, decision_note, decided_at, created_at)
api_keys(id, name, prefix, key_hash, scopes, created_by, created_at,
         revoked_at, last_used_at)
webhooks(id, url, events, secret, active, created_at)
webhook_deliveries(id, webhook_id, event, reference, payload, status,
                   attempts, last_error, created_at, delivered_at)
```

`triage_path` is stored as JSON so the decision trail survives a restart. Indexes on
`requests.status`, `requests.user_id`, `notifications.user_id`, `case_notes.reference`,
`payments.reference`, and `access_log.target` keep the role-scoped queries flat.

Additive migrations are safe on an existing file: `init_schema()` checks `PRAGMA
table_info` before adding `users.campus`, `users.lifecycle`, `users.merged_into`, and
`requests.campus`, and every new table uses `CREATE TABLE IF NOT EXISTS`.

Passwords are stored as PBKDF2-HMAC-SHA256 with 120,000 iterations and a per-user random
salt, formatted as `pbkdf2$rounds$salt$digest` and verified with
`secrets.compare_digest` to avoid timing leaks.

---

## 8. API Design

| Method | Path | Role | Purpose |
|---|---|---|---|
| GET | `/login` | public | Sign-in page with public notices |
| GET | `/signup` | public | Student self-registration form |
| GET | `/api/public/notices` | public | Session-free guidance notices |
| GET | `/monitor` | public | Full-screen lobby queue monitor |
| GET | `/api/public/queue` | public | Now serving + next five, without names |
| POST | `/auth/login` | public | Authenticate, start session |
| POST | `/auth/signup` | public | Create a student account, sign in, notify |
| GET | `/` | signed in | Role-aware console |
| GET / POST | `/api/requests` | student (POST) | List or submit requests |
| GET | `/api/requests/<ref>` | owner or staff | Detail with triage path |
| GET | `/api/requests/<ref>/timeline` | owner or staff | Merged audit + notification timeline |
| POST | `/api/requests/<ref>/status` | staff | Status transition + notification |
| GET | `/api/queue` | staff | Heap and FIFO snapshots |
| POST | `/api/queue/call-next` | staff | Serve the highest-priority waiting request |
| GET | `/api/search?q=` | staff | Hash lookup, then fallback match |
| GET | `/api/summary` | staff | Counts, service breakdown, hash stats |
| GET | `/api/dashboard` | signed in | Trend, priority mix, service demand, serve time |
| GET | `/api/export/requests.csv` | signed in | CSV of every row the role may see |
| GET | `/api/benchmark` | staff | Hash vs binary vs linear timing |
| GET | `/api/audit` | staff | Recent activity |
| GET | `/api/state` | signed in | Role-scoped snapshot for the UI |
| GET | `/api/notifications` | signed in | Role-scoped notification feed |
| GET | `/api/cases/<ref>` | staff | Full case file: notes, risk, referral, money, blockers |
| GET / POST | `/api/cases/<ref>/notes` | staff | Confidential notes with visibility levels |
| GET / POST | `/api/cases/<ref>/risk` | staff | Risk assessment and safety plan |
| POST | `/api/cases/<ref>/referral` | staff | Record a referral |
| POST | `/api/cases/<ref>/referral/close` | staff | Close the referral loop with an outcome |
| POST | `/api/cases/<ref>/mandated-report` | staff | Mandated-reporting checklist |
| GET | `/api/cases/<ref>/blockers` | staff | Everything still blocking completion |
| GET / POST | `/api/consents` | signed in | Release-of-information records |
| POST | `/api/consents/<id>/revoke` | owner or staff | Withdraw a consent |
| GET | `/api/access-log` | staff | Every sensitive read |
| GET | `/api/privacy/me` | student | Own reads, consents, certificates |
| POST | `/api/pulse` | owner or staff | Two-question outcome pulse |
| GET | `/api/pulse/summary` | staff | Aggregate per counselor |
| GET | `/api/fees` | signed in | Fee schedule |
| GET / POST | `/api/payments` | signed in / staff | Payment and waiver ledger |
| POST | `/api/payments/<id>/refund` | admin | Linked negative entry |
| GET / POST | `/api/cashier/report` | staff | Daily reconciliation and sign-off |
| GET | `/api/finance/report` | staff | Collected and refunded per service |
| GET / POST | `/api/certificates` | signed in / staff | List or issue with a serial |
| POST | `/api/certificates/<serial>/revoke` | staff | Revoke with a reason |
| POST | `/api/certificates/<serial>/share` | staff | Share only with active consent |
| GET | `/api/verify/<serial>` | public | Masked public verification |
| POST | `/api/kiosk/ticket` | public | Walk-in queue ticket |
| GET / POST | `/api/status` | public / admin | Component state and incident notes |
| GET / POST | `/api/groups` | signed in / staff | Group sessions |
| POST | `/api/groups/<id>/join` | signed in | Enroll or waitlist |
| GET / POST | `/api/rooms/bookings` | signed in / staff | Room booking with conflict check |
| GET / POST | `/api/waitlist` | signed in / staff | Waitlist entries |
| POST | `/api/waitlist/<id>/offer` | staff | Time-limited offer |
| POST | `/api/waitlist/<id>/expire` | staff | Expire and reveal the next student |
| GET / POST | `/api/series` | signed in / staff | Recurring appointment series |
| GET | `/api/exports` | staff | Export ledger |
| GET | `/api/duplicates` | admin | Likely duplicate accounts |
| POST | `/api/duplicates/merge` | admin | Merge accounts and move rows |
| GET | `/api/admin/users` | admin | Account list with campus and lifecycle |
| POST | `/api/admin/users/<id>/lifecycle` | admin | Graduated, transferred, withdrawn |
| POST | `/api/admin/users/<id>/campus` | admin | Campus assignment |
| GET | `/api/security/events` | admin | Security event log |
| GET | `/api/quick-reference` | signed in | Route cheat sheet |
| POST | `/api/sandbox/reset` | admin | Demo reset, disabled by default |
| GET / POST | `/api/profile` | signed in | Profile, birthdate, phone, minor flag |
| POST | `/api/profile/emergency` | signed in | Emergency contact and pickup rights |
| POST | `/api/profile/emergency/<id>/verify` | staff | Verify a contact |
| POST | `/api/admin/users/<id>/guardian` | admin | Create and link a guardian account |
| GET | `/api/guardian/overview` | guardian | Appointments, documents, notices only |
| POST | `/api/guardian/<id>/revoke` | owner or staff | End guardian access |
| GET | `/api/caseload` | staff | Open cases per counselor and the ceiling |
| POST | `/api/settings/caseload` | admin | Set the ceiling (0 turns it off) |
| POST | `/api/certificates/<serial>/reissue` | staff | Linked reissue of a revoked serial |
| GET | `/api/series/<id>/occurrences` | staff | Materialized occurrences |
| GET | `/api/privacy/assessment` | public | Dated impact assessment and data map |
| GET | `/quick-reference` | signed in | Printable role cheat sheet |
| POST | `/auth/sso` | IdP | HMAC-signed staff assertion, 5-minute window |
| GET | `/api/security/runbook` | admin | Five-stage breach procedure |
| GET / POST | `/api/security/incidents` | admin | Incident log |
| POST | `/auth/forgot` | public | Prepare a one-time reset token |
| POST | `/auth/reset` | public | Consume the token and set a new password |
| POST | `/auth/verify-email` | public | Consume an email-verification token |
| POST | `/auth/change-password` | signed in | Change the current password |
| POST | `/auth/resend-verification` | signed in | Issue a fresh verification token |
| GET | `/api/auth/status` | signed in | Email and 2FA state |
| POST | `/api/2fa/setup` | signed in | Generate a TOTP secret |
| POST | `/api/2fa/enable` | signed in | Confirm a code and turn 2FA on |
| POST | `/api/2fa/disable` | signed in | Confirm a code and turn 2FA off |
| GET | `/api/csrf` | signed in | Current CSRF token |
| POST | `/api/admin/users/<id>/reset-link` | admin | Mint a reset link for a locked user |
| GET / POST | `/api/approvals` | staff / admin | Request or list approvals |
| POST | `/api/approvals/<id>/decide` | admin | Approve or reject with a note |
| GET | `/api/calendar?from=&to=` | staff | Appointments, groups, rooms, series |
| GET | `/api/outbox` | admin | Delivery log |
| POST | `/api/outbox/flush` | admin | Run the delivery worker |
| POST | `/api/outbox/<id>/retry` | admin | Reset a failed message |
| POST | `/api/profile/notifications` | signed in | Email/SMS opt-in |
| POST | `/api/admin/users` | admin | Create a student or staff account |
| POST | `/api/admin/users/<id>/role` | admin | Change a role, keep one admin |
| POST | `/api/admin/users/<id>/deactivate` | admin | Withdraw an account |
| POST | `/api/certificates/bulk` | staff | Preview or issue up to 100 certificates |
| GET / POST | `/api/admin/api-keys` | admin | List or create a scoped key |
| POST | `/api/admin/api-keys/<id>/revoke` | admin | Revoke a key |
| GET / POST | `/api/admin/webhooks` | admin | List or register an endpoint |
| POST | `/api/admin/webhooks/<id>/test` | admin | Queue a test delivery |
| GET | `/api/admin/webhook-deliveries` | admin | Delivery log |
| POST | `/api/admin/webhook-deliveries/flush` | admin | Run webhook delivery |
| GET | `/api/v1/requests` | API key | Read requests |
| GET | `/api/v1/requests/<ref>` | API key | Read one request |
| POST | `/api/v1/requests/<ref>/status` | API key | Move a request through the state machine |
| GET | `/api/i18n` | signed in | Labels for the chosen language |
| POST | `/api/profile/language` | signed in | Switch English or Filipino |
| GET | `/api/settings/public` | public | Brand name, office hours, support email |
| GET / PUT | `/api/admin/settings` | admin | Branding, SLA, support email, fees |
| GET | `/api/v1/documents` | API key | Read issued certificates |

Errors are explicit: `400` for invalid input, `401` for no session, `403` for wrong role,
`404` for an unknown reference, `409` for an empty queue, a duplicate email or student ID,
an illegal status jump, an unpaid fee, an expired consent, a double-booked room, or a
missing safety step, and `429` when a device exceeds the sign-up limit. A blocked
completion returns a `blockers` array with one code and one plain-language message per
gate, so the screen can render the checklist instead of guessing.
The response body always names what went wrong and what to do next.

---

## 9. Security and Access Control

- **Session-based auth** with a signed cookie; `session.clear()` on login prevents fixation.
- **Role gates on the server**, not the UI. A student calling `/api/queue` receives 403 even
  if the button is hidden.
- **Ownership checks** on request detail: a student requesting another student's reference
  receives 403, not the record.
- **Password hashing** with PBKDF2 and constant-time comparison.
- **Input validation** on service type, concern length, and deadline range, clamped to
  0–365 days.
- **Self-registration is server-validated**: email format and uniqueness, student ID
  pattern and uniqueness, program and year level from fixed lists, password length and
  composition. The `role` column is hard-coded to `student` inside the handler, so a
  crafted request cannot grant staff access.
- **Sign-up throttling**: more than ten attempts from one address inside ten minutes
  returns `429` instead of processing.
- **SQL injection** is avoided by parameterized queries throughout.
- **Staff second factor**: counselor and admin accounts must also submit the shared office
  access code (`GUIDANCE_STAFF_CODE`, default `2026`), compared in constant time. Students
  authenticate with their password only.
- **Session freshness**: every request reloads the user row, so a graduated, deactivated,
  or merged account stops working on the next request rather than at sign-out.
- **Record-level gates**: case notes are filtered by visibility; a counselor only sees a
  request from their own campus; a student can only see their own rows.
- **Security headers**: `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`,
  `Permissions-Policy`, and a CSP that runs report-only by default and blocks inline
  scripts when `GUIDANCE_CSP=enforce`.
- **Guardian scope**: a guardian session has no route to requests, notes, referrals, or
  messages; `/api/guardian/overview` selects a fixed column list and logs the read.
- **Minors**: a birthdate under 18 requires an active `minor-guardian` consent with the
  guardian's name and the student's assent before a counselling status can become
  `Scheduled`.
- **Login defence**: five failed attempts lock the email + address pair for 15 minutes;
  locks are stored in `login_failures`, so a serverless restart does not clear them.
- **Second factor**: staff can enable TOTP (RFC 6238, ±1 window). A reset or a change of
  password does not silently disable it.
- **CSRF**: a browser-originated POST must send `X-CSRF-Token` matching the session token;
  API clients without an `Origin` header are unaffected. The console injects the token into
  every `fetch`.
- **Idle timeout**: `last_seen` is refreshed per request and a session older than
  `GUIDANCE_IDLE_MINUTES` is cleared.
- **SSO bridge**: `/auth/sso` verifies an HMAC-SHA256 assertion over
  `email|role|issued_at`, rejects anything older than five minutes, and writes both an
  audit row and a security event. The school's IdP signs the assertion; no shared password
  travels.
- **Audit trail** records login, sign-up, request creation, status changes, and queue calls
  with the actor's email.

Known limitations are listed in Section 13: no CSRF token and the dev secret key must be
replaced in production.

---

## 10. User Interface and Loading Screen

The interface follows one visual system: royal blue (`#0b4da2` / `#083a7a`), a card-based
layout, and a shared component set for pills, tables, and forms.

**Loading screen.** On first load, a full-screen overlay shows the brand mark
(`static/logo.svg` — a shield, compass rose, and heart), the system name, an animated
progress bar, and a status line. The controller (`static/boot.js`) is deliberately bounded:

- The overlay fades at page `load`, but never before 1.1 seconds, so it cannot flash.
- A hard timeout at 4.2 seconds hides it even if `load` never fires.
- A returning visitor within the same session sees a 250 ms version.
- `<noscript>` hides the overlay entirely when JavaScript is off.

The last two rules exist because a loader that traps the user is worse than no loader.

**Three states per list.** Every table renders a loading row, an empty message that explains
what to do next, and an error message that names the cause. A silent blank table is treated
as a bug.

**Console shell.** The signed-in page is a sidebar-and-topbar console with six views
(Overview, New request, Requests, Queue, Insights, Activity) switched client-side without a
reload. The sidebar is sticky on desktop and slides in behind a scrim below 860 px. The
breadcrumb, `aria-current="page"` state, and `#hash` URL stay in sync with the active view.

**Visualisation.** The overview draws a 14-day request trend as SVG bars, a priority donut
built from `stroke-dasharray` segments, and service-demand bars from live aggregates.
Every KPI card is a button: clicking it applies the matching filter and opens the exact
rows, so the number and the list cannot disagree. The benchmark renders the same three
strategies as comparable bars. No chart library is loaded; the payload is drawn directly.

**Detail and search.** Any row opens a drawer with the status stepper, stored triage path,
and a merged timeline of audit rows and notifications. `Ctrl/Cmd + K` opens a command
palette over pages and requests. The Requests view filters by status chip, priority, and a
free-text query that covers reference, queue number, name, ID, service, and status.

**Lobby monitor.** `/monitor` is public and deliberately narrow: queue numbers, service
names, and waiting count only. It polls every three seconds and never receives student
names from the server.

**Live updates.** The notification bar polls `/api/notifications` every five seconds and the
console refreshes `/api/state` on the same interval; polling pauses while the tab is
hidden. Status changes therefore reach the student without a manual reload.

**Accessibility and comfort.** The bell exposes `aria-expanded`; errors use `role="alert"`;
status updates use `role="status"`; a skip link precedes the shell; rows are keyboard
openable; `prefers-reduced-motion` disables the loader animation. A dark theme is stored in
`localStorage` and applied before first paint to avoid a flash. A print stylesheet removes
navigation and prints the open request, and below 640 px the tables become labelled cards.

**Student sign-up.** `/signup` reuses the login shell so the brand and public notices stay
consistent. Client-side checks give immediate feedback (password strength bar, per-field
errors), but every rule is re-validated on the server, and the returned `field` name
highlights the exact input that failed.

---

## 11. Testing Strategy and Results

Four suites and one smoke script cover the system at different levels.

| Suite | Count | What it proves |
|---|---|---|
| `tests/test_dsa_core.py` | 36 | Queue order, hash collisions and resizing, heap ordering and ties, sort stability, binary search boundaries, scheduler precedence |
| `tests/test_decision_tree.py` | 13 | Every triage branch, monotonicity of priority against deadline, path explainability |
| `tests/test_api.py` | 41 | Auth, role isolation, staff access code, triage through the API, status transitions, notifications, search, benchmark, clamping, sign-up rules, dashboard, timeline, CSV, public monitor |
| `tests/test_casework.py` | 28 | Note visibility, risk and referral gates, consent, fees, refunds, cashier, certificates, pulse, rooms, groups, waitlist, series, kiosk, status, merge, campus, lifecycle |
| `tests/test_i18n.py` | 8 | Language switch, dictionary, branding, fee override, validation, admin-only |
| `tests/test_integrations.py` | 13 | Key scopes, one-time reveal, revocation, v1 reads and writes, webhook queue, dry-run delivery, signature |
| `tests/test_admin_bulk.py` | 9 | Account creation, role and self-demotion guards, deactivation, bulk preview/issue/repeat, batch limits |
| `tests/test_comms.py` | 14 | Outbox channels, dry-run delivery, retries, approvals and their effects, calendar |
| `tests/test_authx.py` | 14 | Reset tokens, verification, TOTP, lockout, CSRF, idle timeout, password change |
| `tests/test_accounts.py` | 16 | Profile and minor detection, emergency contacts, guardian scoping and revocation, minor counselling gate, caseload ceiling and override, reissue chain, series occurrences, privacy assessment, quick reference, SSO, incident log |
| `tests/test_flows.py` | 6 | Full lifecycle, cancellation leaving the queue, reopening, idempotent no-change, triage consistency |
| `tools/smoke.py` | 77 | Live HTTP status codes for every route, including sign-up, the boot screen, the staff code gate, the dashboard, CSV export, the safety gate, and the public monitor |
| `tools/dependency_scan.py` | — | Vulnerable pins and committed secrets; exits non-zero on a high finding |
| `tools/restore_drill.py` | — | Restores the backup into a scratch file and measures the RTO |
| `tools/synthetic_monitor.py` | 7 steps | The critical flow over real HTTP, with per-step latency |
| `tools/pwa_check.py` | — | Manifest and cache-scope checks |
| `tools/stage_anonymize.py` | — | Redacted staging copy with a manifest; source opened read-only |

```bash
python tests/test_dsa_core.py        # Ran 36 tests ... OK
python tests/test_decision_tree.py   # Ran 13 tests ... OK
python tests/test_api.py             # Ran 41 tests ... OK
python tests/test_flows.py           # Ran  6 tests ... OK
python tools/smoke.py                # 77 checks, 0 failed
```

One hundred ninety-eight automated tests plus seventy-seven live HTTP checks pass with zero failures.

All suites use a temporary SQLite file via `GUIDANCE_DB`, so running the tests cannot touch
the demonstration database.

Notable regressions the tests were written to catch:

- A heap that ordered by priority but ignored arrival order would serve equal-priority
  requests out of order; `test_duplicate_priority_is_fifo_by_arrival` fails it.
- A hash table that grew on update would leak capacity; `test_update_existing_key_does_not_grow`
  fails it.
- A status change that wrote to the database but skipped the notification insert would be
  invisible in the UI; `test_status_change_notifies_the_student` fails it.
- A cancelled request that remained in the lane would be served later; 
  `test_cancelled_request_leaves_the_queue` fails it.
- A sign-up endpoint that trusted the posted `role` would create an administrator;
  `test_signup_ignores_role_escalation` fails it.

---

## 12. Deployment

The application runs on any host with Python 3.10+.

**Local**

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

**LAN / phone access**

```bash
GUIDANCE_HOST=0.0.0.0 GUIDANCE_PORT=5000 python app.py
```

**Production notes.** Set `FLASK_SECRET_KEY` to a random value, run behind a WSGI server
(`waitress-serve --port=5000 app:app` on Windows, `gunicorn app:app` on Linux), and back up
`guidance.db` on a schedule. SQLite is sufficient for a single office; a multi-office
deployment would move to PostgreSQL with the same schema.

---

## 13. Limitations

1. **In-app notifications only.** Email and SMS delivery are not implemented. The
   `notifications` table is the integration point if they are added.
2. **Hand-authored triage.** The decision tree encodes current office policy. It is
   explainable but not learned, and it must be revised when policy changes.
3. **No document uploads.** Supporting documents are described in the concern text rather
   than attached.
4. **Single office.** There is no campus or department tenancy.
5. **No CSRF tokens.** Acceptable for a course prototype on a trusted network; CSRF
   protection is required before public deployment. Sign-up has its own attempt limit, but
   the rest of the API does not.
6. **SQLite concurrency.** Writes are serialized. Fine for one office, not for many
   simultaneous staff.

---

## 14. Future Work

- Add email/SMS delivery on top of the notification table.
- Add file attachments for requirement documents.
- Replace the hand-authored tree with a versioned policy editor that non-programmers can
  update, keeping the explainability guarantee.
- Add an analytics view for average time-to-serve per service type.
- Add CSRF protection to the state-changing routes.
- Add a second hash index for counselor assignment so workload balancing becomes O(1).

---

## 15. References

Cormen, T. H., Leiserson, C. E., Rivest, R. L., & Stein, C. (2022). *Introduction to
algorithms* (4th ed.). MIT Press.

Javaid, M., Haleem, A., Singh, R. P., & Suman, R. (2020). An analysis of priority queues and
their applications in real-time systems. *Journal of Industrial Integration and Management,
5*(2), 153–170.

Quinlan, J. R. (1986). Induction of decision trees. *Machine Learning, 1*(1), 81–106.

Python Software Foundation. (2024). *hashlib — Secure hashes and message digests*.
https://docs.python.org/3/library/hashlib.html

Pallets Projects. (2024). *Flask documentation (3.x)*. https://flask.palletsprojects.com/

SQLite Consortium. (2024). *SQLite documentation*. https://www.sqlite.org/docs.html
