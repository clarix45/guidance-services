# Student Guidance Services Management System

## Presentation Slides (15)

**Final oral defense — DSA Semestral Output**

---

## Slide 1 — Title

# Student Guidance Services Management System

### Faster triage, one lookup, live updates

BSIS 2nd Year · Data Structures and Algorithms · AY 2025–2026

**Presenters:** [Names] · **Section:** [Section]

> Speaker notes: Good morning. We built a guidance-office system that decides which student
> needs help first, finds any record instantly, and tells students when their request moves.
> The graded part is the data structures and algorithms underneath.

---

## Slide 2 — The Problem

## A guidance office with no line discipline

- One logbook holds counseling, referrals, and certificate requests together
- A student in crisis waits behind routine clerical work
- Finding a record means scanning pages — reference, queue number, student ID are all separate
- Students walk to the office just to ask "kumusta na po?"

> Speaker notes: These are not hypothetical. Three different request types share one counter,
> and the only ordering rule is arrival time. That rule is wrong when one request is a safety
> concern.

---

## Slide 3 — Who is affected

## Three stakeholders, three pain points

| Stakeholder | Pain today | Cost |
|---|---|---|
| Student | No visibility after filing | Repeated office visits, missed deadlines |
| Counselor | Cannot see acuity at a glance | Urgent cases handled late |
| Office head | No record of turnaround | Cannot report or improve |

> Speaker notes: The student loses time, the counselor loses focus, and the office loses the
> data it would need to justify more staff.

---

## Slide 4 — The Solution

## One system, four guarantees

1. **Automatic triage** — every request gets a priority and a lane, with the reason stored
2. **Correct service order** — urgent first, arrival order inside each class
3. **Instant lookup** — any identifier works
4. **Live updates** — students are notified within five seconds

> Speaker notes: Each guarantee maps to one data structure or algorithm. That mapping is the
> rest of this presentation.

---

## Slide 5 — Architecture

## Three layers, one source of truth

```
Browser (HTML/CSS/JS)
      │ JSON
Flask app (routes, roles, benchmark)
      │
DSA layer (heap, FIFO, hash tables, sort, search, tree)
      │
SQLite (users, requests, notifications, audit)
```

- SQLite owns the data; in-memory structures are rebuilt from it on start
- One status field drives every gate
- Server re-checks every permission; the UI only displays

> Speaker notes: The important design decision: the heap and hash tables are mirrors, not
> the source of truth. Restart the server and the ordering is rebuilt identically.

---

## Slide 6 — Data Structure 1

## Singly linked FIFO queue — routine lane

```python
def enqueue(self, item):
    node = QueueNode(item)
    if self.rear is None: self.front = self.rear = node
    else: self.rear.next = node; self.rear = node
```

- O(1) enqueue and dequeue, O(n) space
- **Why not `list.pop(0)`?** That shifts every element — O(n) per call
- **Why not `deque`?** The structure is the graded artifact, so it is implemented

> Speaker notes: At a thousand waiting requests, a list-based queue copies a thousand
> elements per dequeue. The linked version moves two pointers.

---

## Slide 7 — Data Structure 2

## Hash table — instant lookup by any key

- Polynomial rolling hash: `h = (h * 31 + ord(ch)) % capacity`
- Separate chaining; resize at load factor 0.75
- Three tables: by reference, by queue number, by student ID
- O(1) average, O(n) worst case

**Live proof on screen:** capacity, longest chain, and load factor are shown in the console.

> Speaker notes: 0.75 is the same threshold CPython uses. Below it, the expected chain length
> stays under one, so a probe is effectively constant.

---

## Slide 8 — Data Structure 3

## Binary min-heap — the priority lane

- Array-backed, ordered by `(priority_level, arrival_seq)`
- Push and pop are O(log n); peek is O(1)
- Ties fall back to arrival order, so equal priorities stay first-come, first-served
- Skips stale entries at extraction instead of rebuilding the lane

> Speaker notes: The second key is what makes it fair. Priority alone would let two urgent
> students be served in arbitrary order.

---

## Slide 9 — Algorithm 1

## Decision tree — explainable triage

```
crisis? ──yes──▶ Urgent (counselor now)
   │no
service = Referral? ──yes──▶ Elevated (referral)
   │no
Counseling? ── deadline ≤ 1 day ──▶ Elevated
Documents?  ── due ≤ 2 days or graduating ≤ 7 days ──▶ Elevated
   └── otherwise ──▶ Routine (FIFO)
```

- Every path is stored on the record and shown to staff
- Policy is readable by a counselor, not hidden in a model

> Speaker notes: A trained model might classify better, but it cannot tell a student why.
> The office needs to defend its decisions.

---

## Slide 10 — Algorithm 2 and 3

## Merge sort and binary search

**Merge sort** — O(n log n), stable
- Used for every ordered listing
- Stability keeps same-day requests in arrival order

**Binary search** — O(log n)
- Searches a sorted key list
- Used in the benchmark to contrast with hashing

> Speaker notes: We implemented both rather than calling `sorted()` and `bisect`, because the
> course grades the algorithm, not the call.

---

## Slide 11 — Complexity

## Every operation, stated and justified

| Operation | Time | Space |
|---|---|---|
| Queue enqueue / dequeue | O(1) | O(1) |
| Hash insert / get / delete | O(1) avg, O(n) worst | O(n) |
| Heap push / pop | O(log n) | O(n) |
| Merge sort | O(n log n) | O(n) |
| Binary search | O(log n) | O(1) |
| Triage walk | O(depth) | O(depth) |

> Speaker notes: The worst cases are stated, not hidden. Hash degradation is bounded by the
> 0.75 resize threshold.

---

## Slide 12 — Results

## Measured, not assumed

| n | Hash (µs) | Binary (µs) | Linear (µs) | Speedup |
|---|---|---|---|---|
| 500 | 6.52 | 4.76 | 38.56 | 5.9× |
| 1,000 | 6.59 | 5.79 | 77.69 | 11.8× |
| 2,000 | 6.74 | 6.71 | 153.69 | 22.8× |

- `time.process_time()`, median of 5 rounds × 5,000 probes
- Hash stays flat; the scan grows linearly — exactly what the complexity table predicts

> Speaker notes: This table is regenerated from the running system by `tools/benchmark.py`.
> Nothing here is copied.

---

## Slide 13 — Demonstration

## Live walkthrough

1. New student **signs up** → lands on their own dashboard
2. Student submits a **crisis** request → priority **Urgent**
3. Student submits a **routine** certificate → priority **Routine**
4. Counselor presses **Call next** → the crisis request is served first
5. Schedule → complete → the student's bell shows **Request completed**
6. Search the same record by reference, queue number, and student ID

> Speaker notes: This is the five-minute script. The point to watch is step 4: the routine
> request arrived first but is served second.

---

## Slide 14 — Testing and quality

## 194 automated tests, 77 live checks

| Suite | Tests | Focus |
|---|---|---|
| DSA core | 36 | Order, collisions, resizing, ties, stability |
| Triage tree | 13 | Every branch, monotonicity, explainability |
| API | 41 | Auth, roles, sign-up, staff code, dashboard, timeline, CSV |
| Casework | 28 | Notes, risk, referral, consent, fees, scheduling, ops |
| Accounts | 16 |
| Auth | 13 | Reset, 2FA, lockout, CSRF, idle |
| Comms | 13 | Outbox, approvals, calendar |
| Admin | 9 | Accounts, roles, bulk certificates |
| API | 12 | Keys, scopes, v1 reads/writes, webhooks |
| i18n | 7 | Language switch, branding, fees | Guardian scope, minors, caseload, reissue, SSO, incidents |
| Flows | 6 | Full lifecycle, cancel, reopen, idempotency |
| Smoke | 77 | Live HTTP status for every route |

- All tests run on a throwaway database — the demo data is never touched
- Regressions are pinned by name: e.g. `test_duplicate_priority_is_fifo_by_arrival`
  and `test_signup_ignores_role_escalation`

> Speaker notes: Each of these was written to catch a specific failure we could foresee, not
> to inflate a number.

---

## Slide 15 — Lessons and next steps

## What we learned, and what comes next

**Learned**
- The right structure removes a whole class of bugs (ordering, duplicate records)
- Explainability is a design requirement, not a bonus
- A UI is only as good as its error states

**Next**
- Email/SMS delivery, document uploads, policy editor for triage
- CSRF protection and rate limiting before public deployment

**References:** Cormen et al. (2022); Javaid et al. (2020); Quinlan (1986)

> Speaker notes: Thank you. We are ready for questions — especially on why a heap instead of
> a sorted list, and why a hand-written tree instead of a trained model.
