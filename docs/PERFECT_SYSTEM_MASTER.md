# The Perfect System — Final Master Checklist

This is the closing document of the planning set. It does two things:

1. **Audits the existing 210 prompts** and adds the **34 missing capabilities** that a
   guidance office needs before the system can honestly be called complete.
2. **Orders everything into release gates**, so "perfect" is a state you can prove, not an
   opinion.

Combined backlog after this file: **244 unique prompts** across five documents.

| Document | Items | Scope |
|---|---|---|
| `100_PROMPT_BACKLOG.md` | 100 | Whole-system improvements, A–J |
| `50_ADMIN_PROMPTS.md` | 50 | Administrator role |
| `50_INDEX_PROMPTS.md` | 50 | Student portal dashboard |
| `10_OVERALL_SYSTEM_PROMPTS.md` | 10 | Cross-cutting behaviour |
| `PERFECT_SYSTEM_MASTER.md` (this file) | 34 | Gaps that would block a real deployment |

---

## What "perfect" means here

A capability is only done when all five are true:

1. **Wired** — a real endpoint or job does the work; no placeholder button.
2. **Gated** — the server re-checks the rule; the UI never decides alone.
3. **Observable** — a test, curl, or audit row proves it ran and reports the count.
4. **Reversible** — terminal actions have an undo, a confirm, or a documented recovery.
5. **Recorded** — an audit entry exists, plus a notification when a student is affected.

Anything that fails one of the five is listed as a defect, not as "polish".

---

## Part 1 — The 34 missing capabilities

### A. Clinical safety and case management (1–7)

#### 1. **Confidential case notes with visibility levels**

Let a counselor write session notes marked `private` (author only), `team` (counselors and
admin), or `supervisor` (named supervisor), with the chosen level stored per note. Students
never see raw notes; they see only what staff explicitly release. Done when a private note
is invisible to a second counselor in both the API and the drawer, and every read of a
`team` note writes an access row.

#### 2. **Risk assessment and safety plan**

A structured crisis form (risk level, protective factors, immediate actions, who was
contacted, follow-up date) that opens automatically for any P1 request or crisis flag. A
completed safety plan is required before the request can be marked `Completed`, and the
counselor must confirm the follow-up date. Done when a P1 request cannot be completed
without the form and the stored plan appears in the timeline.

#### 3. **Consent for release of information**

A per-student, per-recipient consent record (who may receive what, purpose, expiry, and
signature) that the server checks before any letter, referral, or record is sent outside
the office. Revoking it takes effect immediately. Done when an expired consent blocks the
download with a message naming the consent that lapsed.

#### 4. **Referral closed-loop tracking**

After a referral, record whether the student attended, when, the external outcome, and the
date the loop closed. Referrals without an outcome for 14 days appear on a follow-up list
and escalate after 30. Done when a referral cannot be marked `Completed` without either an
outcome or a documented "student did not attend" note.

#### 5. **Caseload limits and supervision sign-off**

A configurable maximum open case count per counselor, a warning before assigning beyond
it, and a supervisor sign-off step for closures, priority overrides, and crisis plans.
Done when assigning the 21st case at a limit of 20 is refused with the current count and
the supervisor is named.

#### 6. **Session outcome and satisfaction pulse**

A two-question pulse after each completed appointment (goal progress 1–5, "felt heard"
1–5) plus an optional comment. Results aggregate per counselor and service, never per
student publicly, and a low-score streak flags the case for review. Done when a submitted
pulse appears in the aggregate within one refresh and the student can skip it.

#### 7. **Mandated-reporting checklist**

A guided checklist for disclosures that may require reporting (risk to self, risk to
others, abuse, neglect): who was notified, when, reference number, and the decision. The
checklist is required before closing such a case and is visible only to the assigned
counselor, supervisor, and admin. Done when the checklist is required by the server for
flagged cases and the audit row records only the action, not the narrative.

### B. Minors, guardians, and consent (8–11)

#### 8. **Guardian portal with scoped access**

A separate guardian login that shows only the student's appointments, released documents,
and office notices — never notes, referrals, or messages. Access requires an invitation
from the student or office and expires when the student turns 18 or is marked independent.
Done when a guardian token cannot open `/api/requests` or any note endpoint.

#### 9. **Minor consent and assent capture**

For students under 18, store guardian consent plus student assent with separate timestamps,
versions, and channels. A missing guardian consent blocks counseling appointments but not
emergency help. Done when booking a counseling slot for a minor without consent returns a
message that names the missing consent and how to fix it.

#### 10. **Emergency contact and pickup authorization**

Profile fields for emergency contact, relationship, phone, and authorized pickup persons,
editable by the student and verified by staff. The crisis screen shows them first. Done when
a P1 request drawer displays the verified contact before the concern text.

#### 11. **Consent withdrawal with downstream effects**

Withdrawing a consent records the withdrawal, hides future processing, keeps the historical
audit, and notifies the office. Revoking guardian access also ends its sessions immediately.
Done when withdrawal kills guardian sessions on the next request and future reminders stop
without deleting past records.

### C. Money and documents (12–16)

#### 12. **Fee schedule and payment recording**

Per-service fees with free/waived flags, payment method (cash, GCash, Maya, bank), official
receipt number, payer, and timestamp. A request cannot be released until its fee is paid or
waived. Done when releasing an unpaid certificate returns `409` naming the amount due, and a
paid one stores the OR number.

#### 13. **Cashier reconciliation and remittance**

A daily cashier view: collections by method, expected versus counted cash, variance reason,
and a signed remittance report. Variances above a threshold require a supervisor note. Done
when a day closes with a stored report whose totals equal the sum of its payments.

#### 14. **Refund and waiver workflow**

A request for refund or fee waiver with reason, supporting note, and an approval step; the
original payment is never edited. Done when an approved refund creates a linked negative
entry and the ledger still sums to the day's report.

#### 15. **Certificate revocation and reissue**

Revoke an issued certificate with a reason and effective date; the public verification page
then shows `Revoked` with the date, and a reissue gets a new serial linked to the original.
Done when a revoked serial stops verifying as valid within one refresh.

#### 16. **Financial report per service and semester**

Fees assessed, collected, waived, refunded, and outstanding, grouped by service and
semester, with the same numbers as the cashier reports. Done when the report total equals
the sum of payment rows for the period and exports with its filters recorded.

### D. Scheduling and the physical office (17–21)

#### 17. **Group sessions and workshops**

Create a group event (title, capacity, facilitator, room, date), let students join until
capacity, keep a waitlist, and notify the group on changes. Attendance is marked per
student. Done when joining a full group offers the waitlist instead of overbooking.

#### 18. **Room and resource booking**

Bookable rooms and equipment with conflict detection across appointments and groups. The
server refuses overlapping bookings for the same resource. Done when two counselors booking
the same room at the same time produce one success and one `409`.

#### 19. **Waitlist with automatic offer**

When a slot is cancelled, the first waitlisted student receives a time-limited offer
(default 30 minutes) and the slot is released if it expires. Done when the offer expires,
the next student is offered, and both events appear in the timeline.

#### 20. **Recurring appointments and series**

Create a weekly or biweekly series with an end date, edit one occurrence or the whole
series, and keep a per-occurrence status. Done when cancelling one occurrence leaves the
rest intact and the series history shows exactly which one changed.

#### 21. **Walk-in kiosk with printed queue ticket**

A locked-down kiosk page (no navigation, idle reset) where a walk-in student identifies
themselves and receives a printed or on-screen ticket with queue number, service, and
estimated wait. Done when a ticket is created without staff login and appears in the same
queue the staff console reads.

### E. Reliability, security, and compliance operations (22–29)

#### 22. **Security headers and CSP**

Send HSTS, `X-Content-Type-Options`, `Referrer-Policy`, `frame-ancestors`, and a
Content-Security-Policy that first runs report-only, then blocks inline scripts. Done when a
deliberate inline script is blocked in enforcing mode and the report-only log shows no
legitimate violations for a week.

#### 23. **Dependency and secret scanning in CI**

Automated checks for known-vulnerable packages, committed secrets, and outdated runtimes on
every push; a failing high-severity finding blocks the deploy. Done when a planted fake key
in a test branch fails CI with the file and line.

#### 24. **Staging environment with anonymized data**

A second deployment with its own database, seeded from an anonymized copy of production,
used for migrations and demos. Production data never leaves the office machine. Done when a
migration runs on staging first and the runbook records the result before production.

#### 25. **Public status page and incident updates**

A status page (operational, degraded, maintenance) with components (login, API, database,
notifications), manual incident notes, and a history. Staff see the same state inside the
console. Done when setting maintenance shows the banner to students and logs who changed it.

#### 26. **Breach response runbook and notification log**

A documented sequence (detect, contain, assess, notify, review) with owners, time limits,
and a log of who was notified and when. The runbook is linked from the security event log.
Done when a tabletop exercise produces a completed log with dates and no missing owner.

#### 27. **Privacy impact assessment and DPO contact**

A published privacy notice, a data map (what is collected, why, where it lives, who sees
it, how long), the data protection officer's contact, and a dated impact assessment that is
reviewed when a new field or integration is added. Done when the notice version and the
assessment date appear on the privacy center page.

#### 28. **Access log for viewing sensitive records**

Log every read of a case note, referral, or guardian record — not only edits — with actor,
record, time, and purpose. Students can see who opened their record. Done when opening a
team note creates a read row that the student's privacy center lists.

#### 29. **Restore drill with RPO and RTO proof**

A scheduled drill that restores the latest backup into a scratch database, runs the smoke
suite, and records restore time and data loss window. Targets: RPO ≤ 24 hours, RTO ≤ 2
hours. Done when a drill report shows both numbers and a failed drill raises an alert.

### F. Identity, scale, and lifecycle (30–34)

#### 30. **Single sign-on for staff**

SAML or Google Workspace sign-in for counselors and admins, mapped to roles by group, with
a break-glass local admin that is audited. Done when a disabled directory account cannot
sign in and the break-glass login writes a security event.

#### 31. **Duplicate identity detection and merge**

Detect likely duplicates by student ID, email, and name similarity; show a side-by-side
merge that moves requests, notifications, documents, and consents to the surviving account
and keeps a redirect from the old id. Done when merging two test accounts leaves zero
orphan rows and the old reference still resolves.

#### 32. **Multi-campus and office scoping**

Campuses, offices, and service availability per office; staff see their campus by default
and can switch only with permission; reports and queues respect the scope. Done when a
campus counselor cannot open another campus's request by direct URL.

#### 33. **Alumni and graduated status**

A lifecycle status (active, graduating, graduated, transferred, withdrawn) that changes
what the portal shows, stops routine reminders, keeps document access for a defined period,
and archives records per the retention schedule. Done when a graduated account cannot book
a new counseling slot but can still request a certificate within the allowed window.

#### 34. **Printable quick reference and training sandbox**

One-page role cheat sheets (student, counselor, admin) generated from the same route list,
plus a sandbox that resets on demand with fake students so staff can practise without
touching real records. Done when the sandbox reset restores the exact seed counts and the
cheat sheet links every route it names.

---

## Part 2 — Release gates

Nothing ships as "perfect" until every P0 item is green. P1 makes it credible. P2 makes it
pleasant.

### P0 — cannot call the system complete without these

| Area | Items |
|---|---|
| Clinical safety | 1 case-note visibility, 2 risk assessment, 4 referral closure, 7 mandated reporting |
| Consent and minors | 3 release of information, 9 minor consent |
| Money | 12 fees and payments, 13 cashier reconciliation |
| Security | 22 headers and CSP, 23 dependency scanning, 26 breach runbook, 28 read access log |
| Reliability | 24 staging, 29 restore drill |
| Compliance | 27 privacy impact and DPO |
| Existing blockers | 89 rate limiting, 90 CSRF, 91 browser smoke, 93 accessibility audit, 94 load test |

### P1 — needed for a real semester of use

| Area | Items |
|---|---|
| Guardians | 8 guardian portal, 10 emergency contact, 11 consent withdrawal |
| Documents | 15 certificate revocation, 16 financial report |
| Scheduling | 17 group sessions, 18 room booking, 19 waitlist offers |
| Casework | 5 caseload limits, 6 outcome pulse |
| Identity and scale | 30 SSO, 31 duplicate merge, 32 multi-campus |
| Operations | 25 status page, 33 alumni lifecycle |

### P2 — polish that protects adoption

| Area | Items |
|---|---|
| Money | 14 refund and waiver |
| Scheduling | 20 recurring series, 21 walk-in kiosk |
| Enablement | 34 quick reference and sandbox |
| Existing polish | dark mode, print, palette, skeletons, monitor |

---

## Part 3 — Twelve core flows, and the proof for each

A system is only complete if each flow survives open → decide → act → reload → still true.

| # | Flow | Proof required |
|---|---|---|
| 1 | Student signs up and signs in | 201 on sign-up, 200 on login, audit row |
| 2 | Student submits a request | reference + queue number, triage path stored |
| 3 | Staff calls the next student | heap serves P1 before earlier P3 |
| 4 | Staff schedules and completes | state machine enforces order, student notified |
| 5 | Student cancels or reopens | reason stored, queue membership changes |
| 6 | Certificate issued and verified | serial in register, public page says Valid |
| 7 | Payment recorded and released | unpaid release refused, OR stored |
| 8 | Crisis request | P1, safety plan required, contacts shown |
| 9 | Referral closed | outcome or no-show note required |
| 10 | Guardian views released items | cannot read notes or messages |
| 11 | Export and audit | CSV hash and EXPORT row recorded |
| 12 | Restore from backup | smoke suite passes after restore |

---

## Part 4 — Honest boundaries

These are deliberate non-goals, so scope stays finite:

- **No diagnosis or AI triage of clinical risk.** The decision tree classifies service
  urgency; a human makes every clinical judgement.
- **No video-counseling platform.** The office may paste an external meeting link, but this
  system does not host calls.
- **No native mobile app.** The PWA covers install, offline shell, and notifications.
- **No national ID or insurance integration.** Student IDs come from the registrar roster.
- **No real payment gateway in the demo.** Fees and receipts are recorded; card processing
  is out of scope unless the office requires it.

Known demo limits, stated plainly:

- The Vercel build uses `/tmp` SQLite and reseeds on cold start; it is a demo, not the
  production database.
- There is no browser in the build environment, so visual and keyboard checks are manual.
- The 500-record dataset is synthetic; no real student data belongs in the demo.

---

## Definition of done for the whole system

> A registrar can open the console, process one student end to end — verify, schedule,
> collect a fee, release a certificate, undo it — and a reload keeps every change. A
> counselor can run a crisis case without exposing notes, a guardian sees only what was
> released, and an admin can prove who did what, when, and with which version of the data.

When that sentence is true on staging, on a restored backup, and with the P0 table green,
the system is finished.
