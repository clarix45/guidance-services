# 50 Index (Student Portal) Prompts — Student Guidance Services

Student-facing backlog for the dashboard at `/` — the first screen after sign-in.
Separate from `100_PROMPT_BACKLOG.md` and `50_ADMIN_PROMPTS.md`; nothing here repeats an
item from either list. Each prompt has an acceptance check.

---

## A. First screen and layout (1–10)

1. **Time-aware greeting** — "Good morning, Ana" with program and year level, changing by
   the server clock. Done when the greeting matches the hour in the student's timezone.
2. **"What do you need?" service tiles** — Six tiles (counseling, referral, good moral,
   enrollment, absence excuse, scholarship) that open the intake form with the service
   already selected.
3. **Status strip** — Four numbers: open requests, completed, needs-your-action, unread.
   Each opens the filtered list that produced it.
4. **Today's agenda strip** — Appointments and deadlines due today only, with time and a
   "View" action; hidden when the day is empty.
5. **Announcement banner** — Admin-controlled message shown above the fold, dismissible,
   remembered per student, and re-shown when the message text changes.
6. **First-run checklist** — Three steps (complete profile, file a request, turn on
   notifications) with ticks; disappears after all three are done.
7. **Office open/closed badge** — Live status from the office calendar and hours, with
   "Opens 8:00 AM" or "Closes in 40 minutes".
8. **Mobile bottom tab bar** — Home, Requests, Documents, Profile; active tab highlighted,
   hidden on desktop.
9. **Sticky new-request button** — A floating action button that appears after scrolling
   400 px and returns to the top of the intake form.
10. **Section jump links** — Small anchors at the top that scroll to Requests, Documents,
    and Appointments, with the current section highlighted.

## B. Request tracking (11–20)

11. **Progress stepper on each card** — Submitted → In Review → Scheduled → Completed, using
    the real statuses; the current step is filled and the rest are outlined.
12. **Needs-your-action block** — A single list of everything waiting on the student (missing
    requirement, unconfirmed schedule) with one button per item.
13. **Live queue position** — Waiting requests show "3rd in line" and update with the same
    five-second poll as the notification bar.
14. **Estimated release date** — Document requests show a computed date from the service's
    turnaround rule, labelled "estimate" and adjusted when the status changes.
15. **Inline requirement checklist** — Expandable list inside the card showing each
    requirement and whether it is submitted, verified, or missing.
16. **Status filter tabs** — Open / Completed / Cancelled with live counts; the tab choice is
    kept while the page is open.
17. **Detail drawer** — Clicking a card slides a drawer with the full record and the triage
    explanation, without a page reload; `Esc` closes it.
18. **"I still need this" nudge** — On a request that has not moved in three days, one tap
    adds a note for staff and shows "Nudge sent".
19. **Reopen with a reason** — Reopening a completed or cancelled request asks for a short
    reason and shows the same reference with a new timeline entry.
20. **Per-card refresh state** — Each waiting card shows a subtle "updated 5s ago" marker and
    a retry link if its last refresh failed.

## C. Documents (21–27)

21. **Documents vault** — Issued and pending documents in one list with status badges and a
    download action that only appears when the file exists.
22. **Claim stub with QR** — Printable stub containing reference, queue number, serial, and a
    QR code that opens the verification page.
23. **Preview before download** — A first-page preview in a modal, with Download and Print as
    separate actions.
24. **Download all as ZIP** — One button that packages every issued document for the student
    into a dated ZIP.
25. **Copy verification link** — A copy button with "Copied" feedback, so a student can paste
    the link into an employer's form.
26. **Expiry badge and renew** — Documents that expire show "Expires in 14 days" and a Renew
    button that starts a pre-filled request.
27. **Copies selector** — Before requesting a certificate, the student picks 1–3 copies and
    the quantity is stored and shown on the claim stub.

## D. Appointments (28–34)

28. **Booking sheet with availability** — Pick a counselor, then a date and time from a grid
    that only shows genuinely free slots; the chosen slot is reserved for 10 minutes.
29. **Reschedule with reason** — A short reason is required, the old slot is released, and
    the counselor is notified.
30. **Cancel with consequence text** — The dialog states the policy ("two cancellations
    require an office visit") before the student confirms.
31. **Add to calendar** — Generates an `.ics` file with title, counselor, location, and a
    30-minute reminder.
32. **Check-in button** — Enabled 15 minutes before the appointment and disabled after the
    slot ends, with the server re-checking the window.
33. **Appointment history** — A timeline of past appointments with outcome (attended, no-show,
    cancelled) and a link to the related request.
34. **No-show warning** — One free reschedule is allowed; the second no-show shows the policy
    in plain language and requires an office visit.

## E. Notifications and messages (35–40)

35. **Notification center grouped by day** — Today / Yesterday / Earlier, with the message,
    the reference, and a link to the record.
36. **Filter chips by type** — Status, document, appointment, and system, each showing a
    count; the filter persists during the session.
37. **Notification search** — Search by reference or keyword, with an empty state that says
    what to try next.
38. **Quick reply on the request card** — A one-line reply box on the card for the latest
    counselor message, with the full conversation one tap away; unread replies show a badge
    on the card.
39. **Unread badge in the tab bar** — The count appears on the browser title and the mobile
    tab, and clears when the notification center is opened.
40. **Mute one request** — A per-request mute switch that stops notifications for that record
    only, with a visible "muted" marker.

## F. Performance and polish (41–46)

41. **Server-rendered first paint** — Header, greeting, and status strip render from the
    template so there is no blank flash before the first fetch.
42. **Optimistic submit** — A new request appears immediately in the list with a "sending"
    state, then reconciles with the server; a failure rolls the card back with the reason.
43. **Polling that respects the tab** — Pause the five-second poll when the tab is hidden and
    refresh once on focus, so a sleeping phone does not hammer the server.
44. **Last-updated line with retry** — "Updated 12s ago" plus a manual refresh, and automatic
    backoff (5s → 15s → 30s) while the API is failing.
45. **Index accessibility pass** — Skip-to-content link, one `<h1>`, landmarks, logical focus
    order, and a keyboard-only run through submit and drawer open/close.
46. **Text size and motion settings** — Larger-text and reduce-motion toggles stored on the
    profile, applied before first paint to avoid a flash of the wrong size.

## G. Trust and self-service (47–50)

47. **Privacy center** — A page listing exactly which fields staff can see and which stay
    private, with the last-updated date of the privacy notice.
48. **Download my data** — One action producing a ZIP with the profile, requests,
    notifications, and documents in JSON plus a readable PDF.
49. **Policy change banner with re-consent** — When the notice version changes, the student
    sees what changed and must accept before submitting a new request.
50. **Offline banner with queued submit** — When the network drops, a banner explains it, the
    submit button queues the request locally, and it sends automatically on reconnect with
    a clear "sent" confirmation.
