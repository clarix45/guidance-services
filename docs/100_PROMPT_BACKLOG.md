# 100 Improvement Prompts — Student Guidance Services

Target: bring the system to the same breadth and polish as EnrollEase.
Each entry is a self-contained instruction (a prompt) you can hand to a developer or an
AI agent. Numbers 1–100 are unique — no item is repeated under another heading.

Order of work: finish section A and B first (accounts and layout affect every screen),
then C–F (core flows), then G–J (content, reports, operations, delivery).

---

## A. Accounts, sign-up, and access (1–10)

1. **Email verification on sign-up** — Send a 6-digit code to the school email; block the
   dashboard until it is confirmed, and show a "Resend code" button with a 60-second timer.
   Done when an unverified account gets `403` on `/api/state`.
2. **Forgot password** — Add `/forgot` and `/reset/<token>`; tokens expire in 30 minutes,
   are single-use, and every reset writes an `AUDIT` row. Done when an old password stops
   working immediately after a reset.
3. **Student profile page** — Photo, contact number, guardian name, guardian contact, and
   address, editable with a Save button and a change log. Done when a reload shows the new
   values and the audit log names the changed fields.
4. **Change password** — Requires the current password, rejects reuse of the last three, and
   signs out other sessions. Done when the old session receives `401` on the next request.
5. **Idle session timeout** — Warn at 25 minutes, sign out at 30 with a "Stay signed in"
   button. Done when an idle tab returns to `/login?timeout=1`.
6. **Database-level duplicate guard** — `CREATE UNIQUE INDEX` on `users.student_id`, plus a
   friendly `409` that names the field. Done when a second insert with the same ID fails in
   SQL, not only in Python.
7. **Registrar roster import** — Upload a CSV of official student IDs; sign-up validates
   against it and pre-fills the program. Done when an ID outside the roster is refused with
   "Not on the registrar list — visit the office".
8. **Login lockout** — Five failed attempts in ten minutes locks that email for ten minutes
   and logs `LOGIN_LOCKED`. Done when the fifth attempt returns `429`.
9. **Role request workflow** — A student can request counselor access; an admin approves or
   rejects with a reason, and the sidebar changes only after approval.
10. **Staff account creation** — Admin form that creates a counselor/admin with a one-time
    temporary password and forces a password change on first login.

## B. Layout, navigation, and positioning (11–20)

11. **Sticky left sidebar** — Dashboard, New Request, My Requests, Documents, Appointments,
    Profile; the active item keeps a blue left bar and an `aria-current="page"` attribute.
    Done when every page reachable from the sidebar returns `200`.
12. **Top bar with breadcrumb** — `Home / Requests / GR-2026-0007`, plus role pill and an
    avatar menu (Profile, Settings, Sign out). Done when the breadcrumb matches the page.
13. **Command palette** — `Ctrl/Cmd + K` opens a search that jumps to a reference, a student
    ID, or a page. Done when typing `G-0042` opens that request in one keystroke.
14. **Responsive breakpoints** — Test 360, 768, and 1024 px; below 768 the tables become
    stacked cards and the sidebar collapses behind a hamburger.
15. **Spacing and radius scale** — One scale (4/8/12/16/24 px) and one card radius used
    everywhere; remove any ad-hoc margins left in the CSS.
16. **Empty states with a next step** — Every list shows an icon, one sentence, and exactly
    one primary button (e.g. "No requests yet → Create your first request").
17. **Toast notifications** — Bottom-right stack for success and error, auto-dismiss after
    4 s, manual close, and `role="status"`. Inline messages stay for form errors only.
18. **Skeleton loaders** — Replace "Loading…" text with three grey skeleton rows so the
    layout does not jump when data arrives.
19. **Dark mode** — Toggle in the avatar menu, persisted in `localStorage`, respects
    `prefers-color-scheme`, and keeps AA contrast for pills and tables.
20. **Print stylesheet** — Request detail prints on A4 with letterhead, no navigation, and
    the triage path included. Done when `Ctrl+P` preview hides the sidebar.

## C. Request intake (21–30)

21. **Multi-step wizard** — Service → Details → Review → Submit, with a progress bar and
    Back/Next buttons; the Review step summarizes what will be sent.
22. **Service-specific fields** — Certificate: purpose + copies. Referral: specialist +
    reason. Appointment: mode (in-person/online) + preferred time.
23. **Attachment upload** — PDF/JPG/PNG up to 5 MB, stored under `uploads/<reference>/`,
    listed on the detail page with a download link, and rejected with a clear 413.
24. **Draft autosave** — Save the wizard every 10 seconds to `localStorage`; show a
    "Continue where you left off" banner on return.
25. **Duplicate warning** — If the same service was requested in the last 7 days, show the
    old reference and ask "Still need a new one?" before allowing submit.
26. **Preferred schedule** — Date picker plus time slots drawn from counselor availability;
    the chosen slot is stored even before staff confirm it.
27. **Contact preference** — Radio group: in-app, email, SMS; store it on the request and on
    the profile, and respect it in every notification.
28. **Consent and privacy notice** — Required checkbox with a link to the data-privacy note;
    the accepted version and timestamp are stored with the request.
29. **Edit and withdraw** — While the status is `New`, the student can edit the concern or
    withdraw; withdrawing sets `Cancelled` with reason `Withdrawn by student`.
30. **Request timeline** — Detail page lists every event (`created`, `triaged`, `called`,
    `scheduled`, `completed`) with time, actor, and the triage path.

## D. Triage and queue (31–40)

31. **Editable triage policy** — Admin screen listing each rule with its priority weight and
    a live preview ("a graduating student with a 3-day deadline becomes P2").
32. **Manual priority override** — Staff can change priority with a mandatory reason; the
    override, the original value, and the actor are stored on the request and in the audit.
33. **Public queue monitor** — A full-screen page showing "Now serving" plus the next five
    queue numbers, refreshing every 3 seconds, with no student names.
34. **Re-queue / no-show** — Buttons that return a request to the lane with a reason and a
    new arrival sequence, without losing its history.
35. **Counselor workload view** — Cards per counselor with open cases, today's appointments,
    and average serve time; click a card to filter the request list.
36. **Appointment calendar** — Day and week views; drag a block to reschedule and the
    student receives a notification automatically.
37. **SLA timers** — Each priority has a target (P1 15 min, P2 1 day, P3 3 days); the row
    shows a countdown and turns red on breach, and breaches are counted in reports.
38. **Bulk actions** — Checkbox column with "Assign counselor", "Mark scheduled", and
    "Cancel" applied to the selection, each writing one audit row per record.
39. **Queue position estimate** — Students see "3rd in line · about 20 minutes" based on
    the current lane and the average serve time of the last 20 completed requests.
40. **Auto-escalation** — A request `In Review` for over 24 hours is flagged to the admin
    dashboard and highlighted red in the queue.

## E. Documents and certificates (41–50)

41. **Certificate templates** — Good Moral and Certificate of Enrollment rendered to PDF
    with the school letterhead, student name, purpose, date, and counselor name.
42. **Serial number and control log** — Every issued certificate gets a serial
    (`GM-2026-0001`) recorded in a `documents` table with issue date and issuer.
43. **Claim stub with QR code** — Printable half-page slip containing the reference, queue
    number, and a QR code that opens the public verification page.
44. **e-Signature block** — Upload the counselor's signature image once; it is placed above
    the printed name on every generated certificate.
45. **Requirement tracker** — Per-request checklist (submitted, verified, released) with
    timestamps, so a student knows exactly which step is pending.
46. **Bulk certificate generation** — Paste or upload a list of student IDs, preview the
    count, then generate one PDF per student in a single ZIP.
47. **Public verification page** — `/verify/<serial>` shows student name masked, service,
    issue date, and "Valid" or "Not found" with no login required.
48. **Reprint with reason** — A reprint creates a new record linked to the original, records
    the reason (lost/damaged/corrected), and increments the reprint count.
49. **Renewal reminder** — Certificates valid for one semester trigger a reminder 14 days
    before expiry to the student's chosen channel.
50. **Document archive** — Admin page listing every generated document with filters by date
    and service, plus a one-click ZIP download for the filtered set.

## F. Notifications and messaging (51–60)

51. **Email delivery** — SMTP settings page, HTML template with the school logo, and a test
    button that sends to the admin's own address.
52. **SMS for urgent changes** — Provider credentials in settings; only P1 and appointment
    reminders are sent by SMS to control cost.
53. **Message thread per request** — Student and counselor exchange short messages on the
    detail page; each message is stored, timestamped, and visible only to the two parties.
54. **Read state per notification** — Store `read_at`, show an unread badge, and add a
    "Mark all as read" action that survives a reload.
55. **Notification preferences** — A settings page with a matrix of events × channels
    (in-app, email, SMS) saved per user and honoured by the sender.
56. **Daily digest for counselors** — One email at 8:00 AM with new requests, overdue SLAs,
    and today's appointments.
57. **Appointment reminder** — Automatic reminder 24 hours and 1 hour before the schedule,
    with a "Reschedule" link in the message.
58. **Broadcast announcements** — Admin composer with target (all / program / year level),
    preview count, and a log of who received it.
59. **Quiet hours** — No SMS between 10:00 PM and 6:00 AM; queued messages send at 6:05 AM
    and the delay is recorded.
60. **Delivery log with retry** — Every outbound message stores channel, status, error, and
    attempts; failed sends get a Retry button and a visible failure count.

## G. Student portal content (61–70)

61. **Office hours and staff directory** — Cards with counselor name, specialization,
    available days, and office location, visible without signing in.
62. **FAQ knowledge base** — 20+ questions grouped by category (documents, appointments,
    referrals, scholarships) with search and a "Was this helpful?" control.
63. **Self-help resources** — Short articles, a 4-7-8 breathing timer, and a hotline list,
    each with a last-reviewed date so content does not go stale.
64. **Upcoming appointment card** — The dashboard pins the next appointment with date, time,
    counselor, mode, and a Reschedule/Cancel action.
65. **Progress badge** — "3 of 4 requirements complete" with a checklist that links to each
    pending item.
66. **Scholarship bulletin** — List of open scholarships with deadline, requirements, and a
    one-click "Request endorsement" that pre-fills the request form.
67. **Career corner** — Internship postings and resume tips, editable by staff, with an
    "I'm interested" button that notifies the counselor.
68. **Anonymous suggestion box** — Students submit feedback without an account; the admin
    inbox shows the message, date, and program only.
69. **Crisis help card** — Always-visible card with 24/7 hotlines and a one-tap "I need help
    now" button that files a P1 request and notifies the counselor immediately.
70. **Language toggle** — English and Filipino for the student portal, with the choice stored
    on the profile and every label sourced from one dictionary file.

## H. Reports, analytics, and DSA (71–80)

71. **KPI dashboard** — Median time-to-serve, completion rate, backlog trend over 8 weeks,
    and no-show rate, each with a definition tooltip.
72. **Every number is clickable** — Clicking a KPI opens exactly the rows that make it up;
    the count in the header must equal the row count (assert this in a test).
73. **CSV/Excel export** — Export the current filtered view, not the whole table, with the
    filter description in the first row.
74. **Hour-of-day heatmap** — Requests by weekday × hour to justify staffing, with a legend
    and export.
75. **Service funnel** — Submitted → Scheduled → Completed → Cancelled per service with
    conversion percentages.
76. **Benchmark charts** — Store runs for n = 500, 1000, 2000 and draw three lines (hash,
    binary, linear) instead of one table of numbers.
77. **Trie for name search** — Add a trie for prefix search on student names and compare its
    latency against the current linear fallback in the benchmark.
78. **LRU cache in front of lookups** — Cache the last 128 hash hits, expose hit rate in the
    summary, and show the latency difference in the benchmark.
79. **Live complexity page** — Admin page showing each structure's current size, capacity,
    load factor, longest chain, and operation counts.
80. **Audit filters and export** — Filter the activity log by actor, action, and date range,
    then export the filtered rows to CSV.

## I. Administration and operations (81–90)

81. **Settings page** — Office name, logo upload, hours, SLA thresholds, and contact email,
    stored in a `settings` table and used by templates instead of hard-coded strings.
82. **User management** — Searchable table with role change, deactivate, and password reset,
    each guarded by a confirmation dialog.
83. **Soft delete and restore** — `deleted_at` on users and requests, a Recycle Bin view, and
    a Restore action; nothing is removed from the database by a button.
84. **Backup and restore** — Download `guidance.db` from the admin page and restore from an
    uploaded copy behind a typed confirmation ("RESTORE").
85. **Demo data toggle** — One button to load or clear the 500-record sample set, always
    refused when real records exist unless the admin types `RESET`.
86. **Feature flags** — Turn modules on or off from settings without redeploying; each page
    checks the flag server-side.
87. **Health page** — Database writable, disk free, queue depth, last migration, and version,
    returning `503` when a critical check fails.
88. **Maintenance mode** — A switch that shows students a branded maintenance page while
    staff can still sign in.
89. **Rate limiting on every POST** — Per-IP and per-user limits on submit, status change,
    and login, returning `429` with a `Retry-After` header.
90. **CSRF protection** — Token on every state-changing form and API call, verified on the
    server, with a clear error page instead of a silent failure.

## J. Quality, docs, and delivery (91–100)

91. **Browser smoke test** — Playwright script on the deployed URL: sign in → submit → call
    next → complete → assert the student notification appears.
92. **Visual regression** — Screenshot six key screens and compare against baselines in CI,
    failing on layout drift.
93. **Accessibility audit** — Labels on every input, visible focus ring, AA contrast, and a
    keyboard-only run through submit and queue actions.
94. **Load test** — 1,000 requests with Locust; record p50/p95 latency and the first point
    where the queue endpoint exceeds 200 ms.
95. **Error monitoring** — Capture 500s with a request id shown to the user and a matching
    server log line, so a report can be traced in one step.
96. **Branded error pages** — Custom 404 and 500 pages with the logo and a "Back to
    dashboard" button instead of a bare Flask page.
97. **OpenAPI documentation** — Generate a spec from the routes and serve a browsable
    `/api/docs` page for the defense panel.
98. **Deployment runbook** — Environment variables, migration step, rollback command, and a
    post-deploy checklist that ends with three curl checks.
99. **One-command demo reset** — `python tools/reset_demo.py` rebuilds a known state (users,
    500 records, three example appointments) so every demo starts identically.
100. **Rubric self-check page** — A page mapping each rubric requirement to the file and the
     test that proves it, with a green tick only when the test actually passes.
