# 50 Admin Prompts — Student Guidance Services

Admin-only backlog. These are separate from `100_PROMPT_BACKLOG.md`: nothing here repeats
an item from that list. Each prompt is a self-contained instruction with an acceptance
check, written for the administrator role (users, approvals, configuration, permissions,
data governance, reports, operations).

---

## A. Admin dashboard and navigation (1–7)

1. **Admin home with live tiles** — Six tiles: accounts, open requests, overdue SLAs,
   documents issued this month, pending approvals, storage used. Each refreshes every
   10 seconds. Done when every tile opens the exact filtered list behind it.
2. **Admin-only sidebar group** — A separate "Administration" section (Users, Approvals,
   Settings, Reports, Audit, System) with live badge counts. Done when counselors never
   see it and admins see the same counts as the tables.
3. **View as student (impersonation)** — Admin can open a student's dashboard read-only,
   with a persistent orange banner "Viewing as <name> — Exit", and every impersonation is
   logged with the admin's email. Done when the banner follows the admin across pages.
4. **Global admin search** — One box that searches users, requests, serial numbers, and
   documents, grouping results by type with counts. Done when a serial like `GM-2026-0004`
   opens the document record.
5. **Saved views** — Name and pin a filter combination ("P1 overdue", "Unscheduled this
   week") and reload it in one click. Done when the view survives a sign-out.
6. **Recent admin actions feed** — The last 20 admin-only actions (role changes, restores,
   settings edits) on the home page, each linking to its audit row.
7. **Quick actions rail** — Buttons for Create staff, Broadcast, Export report, Backup now;
   each action opens a modal and never runs in one click without confirmation.

## B. Approvals and workflow (8–14)

8. **Scholarship endorsement queue** — Requests needing an endorsement land in one queue
   with student, semester, and attached requirements; Approve/Reject requires a remark.
9. **Two-person rule for certificate release** — A certificate above a configurable serial
   range needs a second admin to confirm before it is marked released.
10. **Priority override approval** — A counselor's manual P1 override becomes a pending
    approval for an admin, with the original and proposed priority side by side.
11. **Case reassignment** — Any staff member can request a transfer of a case; the target
    counselor sees a pending request and accepts or declines with a reason.
12. **Delegation during leave** — An admin sets a delegation window for a counselor; cases
    and approvals move to the delegate automatically and return at the end date.
13. **Approval SLA** — Every approval has a due time; overdue approvals escalate to the
    admin dashboard and are counted in the weekly report.
14. **Approval comments and attachments** — Each approval carries an ordered comment thread
    and optional attachments, visible to whoever decided it.

## C. Configuration (15–23)

15. **Service catalog editor** — Add, rename, reorder, or disable a guidance service; the
    intake form and triage tree read the same list. Done when a disabled service disappears
    from the student form but old records still show their original name.
16. **Triage rule editor with dry-run** — Edit a rule, then replay it against the last 500
    records and show how many priorities would change before saving.
17. **Requirement checklist per service** — Define which documents a service needs; the
    student detail page shows the checklist with per-item status.
18. **Office calendar** — Working hours, holidays, and no-class days; scheduling rejects a
    date outside the calendar with a clear message.
19. **Certificate template editor** — Editable fields (title, body, signatory, seal image)
    with a live preview PDF before saving.
20. **Notification template editor** — Each event has a subject and body with variables
    (`{{student_name}}`, `{{reference}}`), a preview rendered with sample data, and a
    "restore default" action.
21. **Program and year-level lists** — Editable lists used by sign-up, filters, and reports;
    removing a value hides it only for new records.
22. **Branding editor** — Upload a logo, pick the primary colour, and edit the system name;
    templates read these values instead of hard-coded strings.
23. **Email and SMS provider settings** — Host, port, sender, and API key fields with a
    "Send test message" button that reports the exact provider error when it fails.

## D. Permissions and security (24–32)

24. **Role permission matrix** — A module × action grid (view, create, edit, delete) per
    role; the server checks the matrix, not the template. Done when removing `edit` from
    counselor returns `403` on that route.
25. **Field-level masking** — Rules that hide guardian contact or address from counselors and
    show it only to admins; masked values render as `••••` and never reach the browser.
26. **Bulk-action guard** — Any action affecting more than 20 rows requires a typed reason
    and admin confirmation, and writes one audit row per affected record.
27. **Session and device list** — Per user: browser, IP, last seen, with a "Revoke" button
    that invalidates that session only.
28. **Security event log** — Failed logins, lockouts, password resets, role changes, and
    revoked sessions in one filterable list with CSV export.
29. **Two-factor authentication for admins** — TOTP enrolment with recovery codes, required
    for the admin role and skippable for one login only with an audit entry.
30. **Admin IP allowlist** — Optional list of allowed networks for admin routes, with a
    warning when the current IP is not on it and a one-time bypass token.
31. **Tamper-evident audit log** — Each audit row stores a hash of the previous row; a
    verification page shows the first broken link when a row is edited directly in SQL.
32. **Confirmation phrases for destructive actions** — Restore, wipe demo data, and role
    changes require typing a specific phrase, and the phrase is recorded in the audit row.

## E. Data governance (33–39)

33. **Consent ledger** — Every consent stores the policy version, timestamp, and channel;
    the admin can see who accepted which version and re-request consent after an update.
34. **Retention and auto-archive** — Records older than N semesters move to an archive table
    on a schedule, with a report of what moved and a restore path.
35. **Student data export** — One click produces a ZIP with the student's profile, requests,
    documents, and notifications, in JSON plus a readable PDF.
36. **Erasure request workflow** — An admin can anonymize a student while keeping aggregate
    counts, with a legal-hold flag that blocks erasure and explains why.
37. **Schema migration status** — A page listing every migration, when it ran, and whether
    the live schema matches the code; a mismatch blocks the admin home with a warning.
38. **Backup verification** — After each backup, compute a checksum, restore it into a
    temporary file, and report row counts and the result of a smoke query.
39. **Data quality report** — Orphan requests, duplicate emails, missing program, and blank
    required fields, each with a link to fix it in place.

## F. Reports (40–46)

40. **Report builder** — Pick metrics, dimensions (service, program, counselor), and a date
    range, then preview the table and save the definition.
41. **Scheduled weekly report** — Email a PDF summary every Monday at 8:00 AM to a list of
    recipients, with a delivery log and a manual "send now" button.
42. **Document register** — Every issued certificate with serial, student, service, issuer,
    and date; filter by serial range and export the register.
43. **Staff performance report** — Requests served, median time-to-serve, SLA breaches, and
    reopen rate per counselor, with the date range respected.
44. **Demand forecast** — Weekly arrival trend versus available staff hours, with a simple
    projection for the next four weeks and a note on the method used.
45. **Semester archive export** — One action that packages all records, documents, and
    reports for a semester into a dated archive with a manifest.
46. **Targets and variance** — Set KPI targets (serve time, completion rate); the dashboard
    shows the gap in green/amber/red with the number that produced it.

## G. Operations (47–50)

47. **Background job monitor** — Queue depth, last run, failures, and a manual "run now" for
    reminders, digests, and archive jobs, with the duration of each run.
48. **Failed notification console** — Every failed email/SMS with the provider error, a
    retry button, and a bulk retry that respects quiet hours.
49. **Storage usage report** — Database size, uploads size, and backup size with a cleanup
    suggestion, and a warning threshold that appears on the admin home.
50. **Staff changelog** — Admin posts "what changed in the system" notes; staff see an
    unread badge until they open it, and each note records who published it and when.
