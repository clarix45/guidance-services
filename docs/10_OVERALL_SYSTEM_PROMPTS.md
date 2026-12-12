# 10 Overall-System Prompts — Student Guidance Services

Cross-cutting backlog. These ten items do not belong to one screen: each one changes how
the whole system behaves (observability, delivery, language, integration, quality).
Nothing here repeats an item from `100_PROMPT_BACKLOG.md`, `50_ADMIN_PROMPTS.md`, or
`50_INDEX_PROMPTS.md`; the combined set is 210 unique prompts.

Each prompt is a self-contained instruction with an acceptance check.

---

## 1. **One trace ID per action**

Give every state-changing action a single `trace_id`. The audit row, the student
notification, the outbound email/SMS, and the server log line must all carry the same id,
and the request drawer shows it in small text with a copy button. Done when one submit
produces exactly one id in the audit row, the notification row, and the log line, and
searching that id in the Activity view returns the whole chain.

## 2. **Role-aware onboarding tour**

A first-run tour that differs by role: students see submit → track → documents; counselors
see call next → schedule → complete; admins see approvals → settings → audit. Each step
highlights the real element, can be skipped, and never returns once dismissed. Done when a
new account sees step 1 of its own tour and a returning account sees none.

## 3. **Installable PWA with an offline shell**

Add a web app manifest, icons, and a service worker that caches the shell (HTML, CSS, JS,
logo) but never API responses. The app installs to the home screen, opens offline with a
clear "You are offline — actions will queue" state, and syncs when the connection returns.
Done when Lighthouse reports "installable" and an offline reload still renders the last
known shell.

## 4. **Support bundle with redacted diagnostics**

A "Download diagnostics" action for staff that produces a ZIP containing the app version,
schema version, last 200 log lines, a health snapshot, and the browser/user agent — with
student names, emails, and student IDs redacted. Each 500 response shows a short reference
code that maps to a line in that bundle. Done when a bundle contains the code shown to the
user and no full name, email, or student ID.

## 5. **Synthetic monitor for the critical flow**

A scheduled check (every 15 minutes) that signs in as a dedicated test account against the
deployed URL, submits a request, calls next, completes it, and asserts the student
notification appeared. It records latency per step and fails loudly after two consecutive
failures. Done when a deliberately broken status gate turns the check red within 30
minutes.

## 6. **Design system page**

A `/styleguide` page that renders every token (colour, spacing, radius, shadow), every
button variant and state (default, hover, focus, disabled, loading), pills, tables, form
fields with error text, empty/loading/error states, and the dark theme side by side. Each
colour pair shows its measured contrast ratio, and any pair below AA is marked red. Done
when a new component can be copied from this page without inventing a new margin or
colour.

## 7. **Integration API keys and webhooks**

Let the registrar or LMS read and write through scoped API keys instead of a browser
session: `read:requests`, `write:status`, `read:documents`. Keys are created by an admin,
shown once, hashed at rest, revocable, and rate-limited. Outbound webhooks fire on
`request.created`, `request.status_changed`, and `document.issued` with a signature header
and a retry log. Done when a revoked key gets `401` and a failed webhook retries three times
before being marked failed.

## 8. **Bilingual staff interface and message dictionary**

Move every visible string — page labels, validation messages, notification titles, email
bodies — into one dictionary with English and Filipino entries. Students and staff choose
their language on the profile, and the choice applies to future notifications, not just the
current page. Missing keys fall back to English and are listed on the styleguide page.
Done when switching to Filipino changes the sidebar and a newly created notification, and
a test fails if any user-facing string is missing from the dictionary.

## 9. **Export audit ledger**

Every CSV, PDF, or ZIP export writes an `EXPORT` audit row with the actor, the row count,
the filter used, and a hash of the file. An admin page lists exports by date and actor and
can re-download the same filtered set. Done when exporting the same view twice produces two
ledger rows with identical filters and different timestamps, and a student export cannot
appear in another student's ledger.

## 10. **Performance budget and Lighthouse CI**

Set and enforce budgets: first contentful paint under 1.5 s on a mid-range phone, total JS
under 120 KB compressed, CLS under 0.05, and every API under 300 ms at 500 records. A CI
job runs Lighthouse on `/login`, `/`, and `/monitor` and fails the build when a budget is
exceeded, posting the three scores in the pull request. Done when a deliberately added
500 KB library fails CI with the exact metric that broke.
