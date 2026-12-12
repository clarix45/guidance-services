# PROJECT PROPOSAL

## Student Guidance Services Management System

Course: Data Structures and Algorithms

Program: Bachelor of Science in Information Systems (BSIS)

Year Level: Second Year

Academic Year: 2026–2027

---

## 1. Problem Statement and Real-World Context

The guidance office handles counselling appointments, good moral and enrollment certificates,
referrals to specialists, absence excuses, scholarship endorsements, and confidential case
records. During enrollment and examination weeks, many students visit the office at the same
time. When these transactions are managed through a paper logbook and a manual fall-in line,
students experience long waits, uncertain turn order, and repeated follow-ups because nothing
tells them that their request has moved forward.

Manual records also make the office's work harder to defend. A counselor cannot quickly see
which student is next in the priority lane, which certificate is still unpaid, or which referral
has no outcome yet. Finding one record means scanning pages, and the same student's
appointment, certificate, and case notes live in separate folders. Confidential notes may be
read by staff who should not see them, while a guardian receives no controlled way to view
appointments or released documents.

At 500 to 1,000 guidance transactions per semester, the logbook scan and the unordered list
both become measurable delays. The proposed system does not replace the school's entire
student information system. It focuses on organizing guidance requests, the queue, casework,
certificates, and guardian communication, and it will validate the actual workflow through
observation, interviews, and a pilot with the guidance staff before final implementation.

## 2. Proposed Solution and Target Users

Student Guidance Services Management System is a web-based application that gives students a
single place to submit a guidance request, receive a queue number, and follow its status. It gives
counselors a console to work the queue, open a confidential case file, record a risk plan or
referral outcome, collect a fee, and release a certificate. It gives administrators approvals,
account management, and audit evidence, and it gives guardians a deliberately narrow portal for
appointments and released documents only.

### Key Features

1. **Digital queue number generation.** Every request receives a unique reference and queue
   number, so students and staff can identify it without guessing.
2. **Guidance service request registration.** Students choose a service such as counselling,
   good moral certificate, enrollment certificate, referral, or absence excuse, and describe
   their concern in one or two sentences.
3. **FIFO queue management.** Routine requests are served in arrival order through a linked
   first-in, first-out queue, so no one is skipped silently.
4. **Priority-based queue management.** A binary min-heap serves urgent and elevated requests
   first, with arrival order breaking ties, and a rule-based decision tree explains every
   priority decision.
5. **Queue status monitoring.** Students see Waiting, In Review, Scheduled, Completed, or
   Cancelled; the public lobby monitor shows the number being served and the next five without
   names.
6. **Fast student record retrieval.** Authorized staff find a request by reference number,
   queue number, or student ID through a hash table, with a binary-search fallback.
7. **Transaction sorting and filtering.** Requests are sorted by priority and arrival time with
   a stable merge sort, and filtered by status, priority, service, or free text.
8. **Confidential casework.** Counselors write notes marked private, team, or supervisor,
   record a risk assessment and safety plan, close a referral loop, and see exactly which
   gates still block closure.
9. **Certificates, payments, and verification.** Fees, official receipts, waivers, certificate
   serials, public verification, revocation, and linked reissue are recorded in one ledger.
10. **Guardian access and consent.** A guardian account sees appointments and released
    documents only; release of information needs an active, unexpired consent.
11. **Approvals and audit.** Priority overrides, fee waivers, and scholarship endorsements
    need an administrator decision, and every sensitive read or change writes an audit row.
12. **Reporting and integrations.** A 14-day trend, service demand, serve time, benchmark,
    CSV export, scoped API keys, and signed webhooks support the office and the registrar.

### Target Users

- **Students** who need counselling, a certificate, a referral, or a follow-up.
- **Guidance counselors** who work the queue, keep case notes, and release documents.
- **Guidance administrators** who approve overrides, manage accounts, and review the audit.
- **Guardians** who need appointment and released-document visibility.
- **Registrar or LMS staff** who read or update requests through a scoped API key.

## 3. Data Structures and Algorithms

The project implements at least three data structures and two non-trivial algorithms, and
each one is used in the real request path rather than shown only in a demonstration page.

### 3.1 Data Structures

**A. Singly linked FIFO queue.** Routine requests enter a linked queue and leave in arrival
order. Enqueue and dequeue are O(1); a Python list with `pop(0)` would be O(n) per dequeue
and would slow down as the queue grows.

**B. Hash table with separate chaining and resize at load factor 0.75.** Requests are indexed
by reference number, queue number, and student ID. Lookup is O(1) average and O(n) worst
case. The table resizes so the longest chain stays short even with 1,000 records.

**C. Binary min-heap.** The priority lane is a complete binary tree stored in an array. Push
and pop are O(log n), and equal priorities fall back to arrival order, so the heap is stable
from the student's point of view.

### 3.2 Algorithms

**A. Priority-based scheduling with a decision tree.** A rule-based tree reads the service
type, crisis flag, graduating status, and days to deadline, then returns a priority level and a
lane. The stored path explains the result to the student and the auditor. Urgent P1 requests
are served before earlier routine requests, which is the purpose of the heap.

**B. Merge sort.** Every ordered listing (priority then arrival, audit timeline, service
breakdown) uses a stable top-down merge sort with O(n log n) guaranteed time. Stability keeps
same-day requests in the order they were filed.

**C. Searching.** Hash lookup retrieves a record by unique identifier in O(1) average time.
A binary search over a sorted key list demonstrates O(log n) retrieval and is compared with
linear scan in the live benchmark.

### 3.3 Expected Time Complexity Analysis

| Operation or Algorithm | Expected Time Complexity |
|---|---|
| Queue enqueue | O(1) |
| Queue dequeue | O(1) |
| Hash table lookup | O(1) average, O(n) worst case |
| Hash table insert or resize | O(1) average, O(n) on resize |
| Binary heap insertion | O(log n) |
| Binary heap removal | O(log n) |
| Merge sort | O(n log n) |
| Binary search | O(log n) |
| Decision-tree triage | O(depth) <= O(k) features |

The technical documentation records the space complexity of each implementation, the
assumptions behind the analysis, and the measured results on the 500-record dataset.

## 4. High-Level System Architecture

The system has four main components: the user interface, application logic, the data
structures and algorithms layer, and data storage.

**A. User Interface (Frontend).** Server-rendered HTML, CSS, and JavaScript provide the
student portal, the counselor and admin console, the guardian portal, the public lobby monitor,
the certificate verification page, and the walk-in kiosk. The console is responsive, installable
as a PWA, and available in English and Filipino.

**B. Application Logic (Backend).** Flask routes validate input, enforce role and state gates,
generate references and queue numbers, coordinate notifications, and call the DSA layer.
Server-side gates are the source of truth; the interface only displays what the server allows.

**C. Data Structures and Algorithms Layer.** `dsa_core.py` implements the linked queue, hash
table, binary heap, merge sort, and binary search. `decision_tree.py` implements triage. The
same structures power the live benchmark, so the graded behavior is observable in the app.

**D. Data Storage (Database).** SQLite stores users, requests, notifications, audit rows,
case notes, risk assessments, referrals, consents, payments, certificates, approvals, API keys,
and webhook deliveries. Indexes on status, user, reference, and access targets keep the
role-scoped queries flat.

### System Workflow

1. The student signs in and submits a guidance request.
2. The server validates the input, generates a reference and queue number, and stores the
   triage path.
3. The request is indexed in the hash table and placed in the routine FIFO queue or the
   priority heap according to the decision tree.
4. The counselor opens the queue, calls the next eligible request, and opens its case file.
5. The counselor records notes, a risk plan, a referral outcome, a payment, or a certificate as
   the case requires; the server refuses a transition while a gate is incomplete.
6. The student and guardian see the allowed status and documents; the lobby monitor shows
   queue numbers without names.
7. The system keeps the audit and access logs, and reports and exports read from the same
   records.

## 5. Proposed Technology Stack

**A. Programming Language: Python.** Backend logic and every data structure and algorithm
are written in Python.

**B. Backend Framework: Flask.** Flask handles routing, sessions, role gates, JSON APIs, and
server-rendered pages.

**C. Frontend: HTML, CSS, and JavaScript.** Jinja templates, hand-written CSS, and vanilla
JavaScript provide the console, drawer, command palette, charts, and mobile layout. No chart
library is required; the SVG charts are drawn from live aggregates.

**D. Database: SQLite.** A single SQLite file stores the records and audit trail. It is easy to
back up, restore, and anonymize for staging, and it keeps the demo self-contained.

**E. Version Control: Git and GitHub.** Every change is committed with a message, and the
repository includes the full commit history and CI workflow.

**F. Cloud Hosting: Vercel.** The live demo is deployed on Vercel, with a serverless entry point
and a seeded 500-record dataset.

**G. Development Environment: Visual Studio Code.** Used for editing, debugging, and running
the test suites.

**H. Testing Tools: Python unittest and project tools.** `unittest` covers the DSA core, triage,
API, flows, casework, accounts, authentication, communications, admin, and integrations.
Smoke, accessibility, PWA, dependency, restore, synthetic, and load tools provide the
non-functional evidence.

**I. Security Controls.** Passwords use PBKDF2-HMAC-SHA256 with a per-user salt. Staff
accounts add a shared office code and optional TOTP. Sessions are re-checked on every
request, state-changing browser posts need a CSRF token, and security headers are set on
every response.

## 6. Testing and Performance Evaluation

### A. Functional and Unit Testing

Functional and unit tests verify queue order, hash collisions and resizing, heap stability, triage
branches, duplicate references, empty queues, illegal status jumps, role isolation, staff access
codes, consent expiry, unpaid releases, and approval gates. The suite currently passes 198
automated tests and 77 live HTTP smoke checks with zero failures.

### B. Performance Testing

A synthetic dataset of 500 requests is loaded into a throwaway database. The project measures
hash lookup, binary search, and linear scan, and reports the speedup. A concurrent load test
runs signed-in reads against the live app and records p50, p95, and the maximum. The current
run reports a p95 under 500 ms, and the measured numbers are compared with the expected
complexities in Section 3.3.

### C. Security and Accessibility Evaluation

Role-scoped API tests confirm that a student cannot read another student's request, a guardian
cannot reach notes or referrals, and a counselor cannot decide an approval. A static
accessibility audit checks labels, alternative text, page language, and the skip link. A PWA
check confirms that only public pages and static assets are cached, never API responses or
signed-in HTML.

### D. Acceptance Criteria

The system is accepted when a registrar can process one student end to end (open, verify,
schedule, collect a fee, release a certificate, undo it) without leaving the console, and a
reload keeps every change. A crisis case must be impossible to close without a safety plan, and
an unpaid certificate must be impossible to release.

## 7. Expected Outcomes

1. A working guidance services application that organizes requests, appointments, casework,
   certificates, and payments in one place.
2. Unique references and queue numbers, with a public monitor that shows the number being
   served without exposing names.
3. Correct FIFO and priority behavior, including stable ties and an explainable triage path.
4. Fast retrieval and sorting through a hash table, binary heap, merge sort, and binary search.
5. Confidential casework that respects note visibility, consent, and guardian scope.
6. A defensible audit trail for sensitive reads, status changes, approvals, and exports.
7. A tested, documented system with a 500-record dataset, 198 automated tests, and 77 live
   smoke checks.
8. A complete project package: source repository, technical documentation, user manual, demo
   script, presentation slides, and a live deployment.

## 8. Conclusion

Student Guidance Services Management System aims to improve how the guidance office
organizes requests, serves the queue, protects confidential records, and communicates with
students and guardians. By combining a FIFO queue, a hash table, a binary min-heap, a
decision tree, merge sort, and binary search in a realistic workflow, the project demonstrates
how Data Structures and Algorithms solve an administrative problem that students and staff
actually experience.

The implementation will be refined with the guidance office's feedback and evaluated on
functionality, correctness, efficiency, security, accessibility, testing, and compliance with the
course requirements. The final package will include the source code, documentation, dataset,
test results, demonstration video, and presentation slides.
