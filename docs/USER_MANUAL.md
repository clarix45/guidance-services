# Student Guidance Services — User Manual

This manual explains how to install, run, and use the Student Guidance Services Management
System. It has three audiences: the person installing it, students, and guidance staff.

---

## 1. What you need

- A computer with Python 3.10 or newer
- A web browser (Chrome, Edge, Firefox, or Safari)
- About 50 MB of free disk space

Nothing else. The database is a single SQLite file created on first run.

---

## 2. Installing and running

Open a terminal in the project folder and run:

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

You will see:

```
 * Running on http://127.0.0.1:5000
```

Open that address in your browser. The first page is the sign-in screen.

**To let a phone on the same Wi-Fi connect**, start it with:

```bash
GUIDANCE_HOST=0.0.0.0 python app.py
```

Then browse to `http://<computer-ip>:5000` from the phone.

**Windows note:** if `python` opens the Microsoft Store, use `py -3` instead.

---

## 3. Signing in

The demo accounts are listed on the sign-in page. Click one to fill the form, or type:

| Role | Email (or short name) | Password | Access code |
|---|---|---|---|
| Student | `student@guidance.edu` or `student` | `student123` | — |
| Counselor | `counselor@guidance.edu` or `counselor` | `counselor123` | `2026` |
| Admin | `admin@guidance.edu` or `admin` | `admin123` | `2026` |
| Guardian (demo) | `guardian@guidance.edu` or `guardian` | `guardian123` | — |

**Staff sign-in takes two steps.** Type the staff email (or just `counselor` or `admin`),
the password, and the four-digit office code `2026`. The code field appears automatically
when a staff account is typed and stays hidden for students, who only need their password.
If the staff account has two-factor turned on, a third field asks for the six-digit
authenticator code.

**Locked out?** Five wrong passwords lock that email and device for 15 minutes. Use
**Forgot your password?** on the sign-in page, or ask an administrator to mint a reset link.
A reset link works once and expires after 30 minutes, and it signs out every other session.

**What the loading screen means.** When the page opens, a blue screen with the shield logo
appears for about a second while the app loads. It disappears by itself. If the network is
slow, it disappears after at most four seconds — you are never stuck behind it.

The sign-in page also shows **Guidance notices** on the left: office hours, the urgent-help
notice, and the document turnaround time. These are visible without signing in.

---

## 4. For students

### 4.1 Creating your own account

If the office has not given you an account, click **Create an account** under the sign-in
form (or open `/signup`).

| Field | Rule |
|---|---|
| Full name | Letters, spaces, and `. ' -` only |
| School email | A real email address, one account per email |
| Student ID | Format `2025-0001` |
| Program | Choose from the school's list (BSIS, BSED, BEED, BSA, BSCRIM, BSBA, BSHM, BSCS) |
| Year level | 1st to 4th Year |
| Password | At least 8 characters, with one letter and one number |

The password strength bar turns from red to green as the password gets stronger. A
successful sign-up signs you in immediately, sends a welcome notification, and takes you to
your dashboard.

If a field is rejected, a red message appears directly under that field — for example
*"Use the school ID format 2025-0001."* Nothing is saved until every rule passes.

### 4.2 Submitting a request

1. Sign in with your student account.
2. Click **New request** in the left sidebar (or the button on your overview).
3. Choose a **Service**:
   - Counseling Appointment
   - Referral to Specialist
   - Good Moral Certificate
   - Certificate of Enrollment
   - Absence Excuse
   - Scholarship Endorsement
   - Other Guidance Service
4. Type your **Concern / purpose** in one or two sentences. Example: *"I need a good moral
   certificate for my scholarship application."*
5. Set **Days until you need it** (0–365).
6. Tick **Graduating student** if you are graduating this year.
7. Tick **Urgent / safety concern** only if you need immediate help. This sends your request
   straight to a counselor.
8. Click **Submit request**.

You will see a green message with your **queue number**, for example:

```
Request submitted. Your queue number is G-0007.
Triaged as Document due within two days (Documents desk).
```

The request now appears in **My requests** with its reference, queue number, priority,
status, and schedule.

### 4.3 Understanding your priority

| Priority | Meaning | Typical cause |
|---|---|---|
| **Urgent** | Seen immediately | Safety concern |
| **Elevated** | Seen before routine work | Specialist referral, same/next-day counseling, deadline within two days, graduating document within a week |
| **Routine** | Served in arrival order | Everything else |

Priority is set by the office's rules, not by the form. The office can explain exactly why
your request received its priority.

### 4.4 Following your request

Your **Overview** shows four clickable numbers — open requests, completed, scheduled, and
what is waiting on you — plus a 14-day trend of your own requests. Clicking a number opens
exactly the rows behind it.

Open **My requests** for the full list. Click any row to open the detail drawer: the status
stepper, the reason your request received its priority, and the full timeline. Press
`Esc` to close it.

The **notification bar** at the top of the page shows the latest update and a counter for
new messages. It refreshes every five seconds.

| You will be notified when | Message |
|---|---|
| You submit | Request received — GR-2026-0007 |
| Staff start reviewing | Your request is being reviewed |
| A schedule is set | Schedule confirmed |
| The request is finished | Request completed |
| It is cancelled | Request cancelled |
| It is reopened | Request reopened |

Click the bell for the full list.

### 4.5 My records

**My records** has three parts:

- **Certificates** — every serial issued to you, its service, issue date, and whether it is
  still valid. The serial can be checked by anyone at `/verify` without signing in.
- **Who opened my record** — each staff member who read a team or supervisor note, with the
  date and the stated purpose. Private notes never appear here because no one else can read
  them.
- **Consents** — release-of-information records with the recipient, scope, and expiry. Press
  **Revoke** to withdraw one; sharing stops on the next request and the withdrawal is
  audited.

The privacy centre at `/privacy` explains what is collected, who sees it, and how long it
is kept.

### 4.6 Profile and emergency contacts

- **Profile** takes a birthdate and a phone number. The birthdate is optional; if it shows
  the student is under 18, the system treats them as a minor for counselling.
- **Emergency contacts** hold a name, relationship, phone, and whether the person may pick
  the student up. Three contacts is the maximum. Staff verify a contact before a crisis
  screen relies on it.
- A minor's counselling appointment needs a **guardian consent with the student's assent**
  before it can be scheduled. The consent is recorded with the guardian's name.

### 4.7 Guardian access

If the office links a guardian account, the guardian signs in at the same page and lands on
`/guardian`. That page shows appointments, released documents, and office notices — never
case notes, referrals, or messages. The student can revoke the link from **My records**.

### 4.8 Settings

**Settings** in the sidebar covers:

- **Account** — whether the email is verified, a **Resend verification** button, and a
  change-password form (8+ characters, at least one letter and one number).
- **Two-factor** — staff can set up an authenticator: press **Set up 2FA**, add the secret to
  the app, confirm a six-digit code, and the next sign-in asks for a code. Disabling needs a
  current code.
- **Profile and emergency contacts** (students) — birthdate, phone, and up to three contacts
  with pickup permission.

A session that sits idle for an hour is signed out. Every state-changing action from the
browser carries a page token, so a copied request from another site is refused.

---

## 5. For counselors and admins

### 5.1 The console

The left sidebar has **Overview**, **Requests**, **Queue**, **Insights**, **Activity**, and
a link to the public **Lobby monitor**. The top bar shows where you are, a global search
button (`Ctrl/Cmd + K`), and the theme toggle.

**Overview** has four clickable KPI cards — **Waiting**, **Urgent (P1)**, **Scheduled**,
and **Completed** — a 14-day trend chart, a priority donut, service demand bars, the latest
requests, and whether the office is open. Clicking a card opens the matching rows in
**Requests**.

**Queue** shows the two lanes:

- **Priority lane (heap)** — urgent and elevated requests, in service order.
- **Routine lane (FIFO)** — routine requests in arrival order.

Queue positions and a rough wait estimate appear under the lanes.

### 5.2 Calling the next student

Click **Call next**. The system serves the highest-priority waiting request, marks it
**In Review**, assigns you as counselor, and notifies the student. The message confirms who
was served:

```
Serving G-0007. Juan Dela Cruz — Good Moral Certificate.
```

If the lane is empty you get a clear message instead of a silent failure.

### 5.3 Moving a request through its lifecycle

Each row in **All requests** shows only the actions that are valid for its current status:

| Current status | Buttons |
|---|---|
| New | **Start review**, **Cancel** |
| In Review | **Schedule**, **Complete**, **Cancel** |
| Scheduled | **Complete**, **Cancel** |
| Completed | **Reopen** |
| Cancelled | **Reopen** |

Every click writes the change to the database, adds an activity-log entry, and notifies the
student. A change that produces no difference (for example pressing the same status twice)
is a no-op and does not create a duplicate notification.

**Schedule** sets tomorrow at 9:00 AM by default. You can adjust the date and time on the
request afterwards.

### 5.4 Searching

Open **Requests** and type in the search box — the table filters as you type. You can use:

- Reference number: `GR-2026-0007`
- Queue number: `G-0007`
- Student ID: `2025-0007`
- Part of a student's name
- A service name or status

Combine the search with the **status chips** and the **priority** filter. Press Escape to
clear the search. `Ctrl/Cmd + K` opens the command palette from any page, which jumps to a
page or opens a request without touching the table.

### 5.5 The request drawer

Click any row in **Requests** or **Overview**. The drawer shows the student, program,
schedule, concern, the status stepper, the stored triage path, and a merged timeline of
audit events and notifications. The same buttons as the table appear at the bottom, plus
**Print** for a paper copy.

### 5.6 Insights and activity

- **Requests per service** — a bar chart of volume by service type.
- **Serve time and ageing** — average hours to complete, completed count, total in scope.
- **Hash table** — live capacity, records indexed, longest chain, and load factor. This is
  the graded data structure made visible.
- **Run DSA benchmark** — compares hash lookup, binary search, and linear scan on the
  current records, shows the speedup, and draws the comparison.
- **Activity** — the audit log: who did what, to which reference, and when.

### 5.7 Monitor, export, and theme

- **Lobby monitor** (`/monitor`) is a public full-screen page showing the queue number being
  served and the next five, with no names. It refreshes every three seconds.
- **Export CSV** downloads the rows you are allowed to see, with a timestamped filename.
- The **theme** button (half-circle icon in the top bar) switches dark mode. The
  choice is remembered on that browser.

### 5.8 The casework file

Open **Casework** and click a row — or open any request and scroll the drawer. The case file
adds what a paper folder holds:

- **Before this case can close** — the exact gates still blocking completion. A P1 case
  needs a risk assessment and a supervisor sign-off; high or imminent risk also needs the
  mandated-reporting checklist; a referral needs a closed outcome.
- **Confidential notes** — write one and choose **Team** or **Private (me only)**. An
  administrator can also mark **Supervisor only**. A private note is invisible to every
  other counselor, in both the API and the screen.
- **Safety plan** — risk level, protective factors, actions agreed, who was contacted, a
  follow-up date, and the supervising staff member.
- **Referral** — the office referred to, then whether the student attended and what the
  outcome was.
- **Money and documents** — the fee, what was paid or waived, every receipt, and the
  certificate serial if one was issued.

The **Complete** button refuses while any gate is red, and the message names the missing
step. This is a server rule, not a screen trick.

### 5.9 Money and certificates

- **Fees** — Good Moral Certificate ₱50, Certificate of Enrollment and Grades ₱30, and no
  fee for counselling, referrals, or absence excuses.
- **Record a payment** with the method (cash, GCash, Maya, bank) and the official receipt
  number. A waiver is allowed with a note.
- **Issue a certificate** only when the request is completed and the fee is paid or waived.
  The system assigns a serial such as `GS-2026-000001`.
- **Share outside the office** requires an active release-of-information consent; an
  expired or revoked consent blocks it and names the reason.
- **Revoke** a certificate with a reason. `/verify` then shows `revoked` with the date.
- **Cashier** closes a day: expected versus counted, with a written reason for any variance
  over ₱1. **Insights** shows the finance report per service.

### 5.10 Groups, rooms, and the kiosk

- **Groups** take a capacity. Joining a full group returns a waitlist place instead of
  overbooking, and attendance is marked per student.
- **Room booking** refuses an overlapping time for the same room and shows the clash.
- **Waitlist** offers a slot for 30 minutes; expiry reveals the next waiting student.
- **Kiosk** (`/kiosk`) issues a queue number with no login. It joins the same queue the
  console serves, and it is rate-limited per device so one screen cannot flood the queue.

### 5.11 Status and privacy

- **System status** (`/status`) lists login, API, database, notifications, and documents.
  An administrator can set a component to degraded or maintenance with a note; the change
  is logged.
- **Privacy centre** (`/privacy`) is public and states the data map, retention, and the data
  protection officer's contact.
- **Design system** (`/styleguide`) shows every token and component state, including the
  contrast of each colour pair.

### 5.12 Caseload ceiling

An administrator sets a maximum number of open cases per counselor at
`POST /api/settings/caseload` (0 turns it off). Assigning a case or pressing **Call next**
beyond the ceiling is refused with the current count and the limit. An administrator may
override with a written reason, and the override is audited.

### 5.13 Approvals

Some actions need a second person. Open **Approvals**, choose the kind, type the reference
and the reason, and send it. An administrator sees the queue and either **approves** or
**rejects** with a note.

- **Priority override** — after approval the request becomes P1 or P2.
- **Fee waiver** — after approval a waiver row is written, so the release gate opens.
- **Certificate release** and **scholarship endorsement** — the decision is recorded with
  the reason and the decider.
A duplicate pending request for the same reference is refused.

### 5.14 Calendar

**Calendar** shows appointments, group sessions, room bookings, and recurring occurrences
for a date range (120 days maximum). Use it to spot a double booking or a day with no
counsellor.

### 5.15 Outbox

Every email and SMS is written to **Outbox** first, so a slow provider never fails a
student's request. An administrator can **Run delivery** or retry one message. With no
provider configured the message stays `queued`; `tools/send_outbox.py` is the cron entry
point. Students choose email or SMS in **Settings**.

### 5.16 Users and bulk certificates

**Users** (admin only) lists every account. From here you can create a student, counselor,
or admin account, change a role, set a campus, mint a 30-minute reset link, or deactivate an
account. You cannot remove your own admin role, deactivate yourself, or leave the school
with no administrator.

**Certificates** takes a list of references, one per line. **Preview** shows which are ready
and which are blocked, with the reason. **Issue certificates** processes up to 100 at once;
a reference that already has a valid certificate is skipped instead of duplicated.

### 5.17 API keys and webhooks

An administrator can let the registrar or LMS read and write without a browser session:

- **API keys** — create a key, choose scopes (`read:requests`, `write:status`,
  `read:documents`), and copy it once. Send it as `X-API-Key`. Revoke it at any time.
- **Webhooks** — register an HTTPS URL and the events it wants (`request.created`,
  `request.status_changed`, `document.issued`, or `*`). Each POST carries
  `X-Guidance-Signature: sha256=...`, an HMAC of the body using the endpoint secret.
  Failed deliveries retry three times and appear in the delivery log.

### 5.18 Offline and installation

The console is installable: open the browser menu and choose **Install app**. A service
worker caches only public pages and static assets (CSS, JS, logo); the signed-in console is
network-only, and API responses are never cached. When the
connection drops, a banner says so and already-loaded pages keep working; new actions wait
for the network.

### 5.19 Language and office settings

- **Language** — the top-bar button switches English and Filipino. The choice is stored
  on the account, so the next sign-in uses it.
- **Office settings** (admin, inside Settings) — brand name, office hours, support email,
  SLA hours, and the three document fees. A change is audited and applies on the next page
  load; no deploy is needed.

### 5.20 Reissue and SSO

- **Reissue** a certificate with a reason. The original becomes `revoked`, the new serial is
  linked to it, and `/verify` reports the old one as invalid and the new one as valid.
- **SSO** — when `GUIDANCE_SSO_SECRET` is set, the school's identity provider can sign
  `email|role|issued_at` with HMAC-SHA256 and post it to `/auth/sso`. Assertions older than
  five minutes are rejected, and every SSO sign-in writes an audit row and a security event.

---

## 6. For administrators

Admins have every counselor action plus:

- **Benchmark** access from the Insights panel
- **Activity log** access through `/api/audit`
- Account seeding on first run
- **Access log** of every sensitive read, and the **security event** log
- **Duplicate scan and merge** — move requests, notifications, and consents to the account
  that survives, then close the old one
- **Lifecycle and campus** — mark a student graduated, transferred, or withdrawn and assign
  a campus. A graduated student can still request a certificate but cannot book counselling
- **Status page** control, and the **sandbox reset** on a demo machine
  (`GUIDANCE_ALLOW_SANDBOX=1`)
- **Incident log and breach runbook** — five stages, each with a named owner and a written
  note. The runbook is in `docs/BREACH_RESPONSE_RUNBOOK.md`
- **Password reset link** for a locked-out account:
  `POST /api/admin/users/<id>/reset-link` returns a one-time link, valid for 30 minutes
- **Staging copy** — `python tools/stage_anonymize.py` writes a redacted database and a
  manifest; the source is opened read-only

There is no separate admin screen; the console adapts to the signed-in role.

---

## 7. Common questions

**A student says they cannot see their request.**
Confirm they are signed in as that student. Students only see their own requests; this is
enforced on the server, not just hidden in the page.

**The urgent counter is higher than the priority lane.**
The urgent counter counts every urgent request ever filed, including completed ones. The
lane shows only those still waiting.

**A notification did not appear.**
The bar polls every five seconds. Wait one cycle, or reload. If it still does not appear,
check the student's account — notifications are scoped per user.

**Can I undo a completion?**
Yes. Completed and cancelled requests offer **Reopen**, which returns them to the waiting
queue and notifies the student.

**How do I reset the demo data?**
Stop the app, delete `guidance.db`, and start it again. The database is recreated and seeded.
Do not delete the file while the app is running.

---

## 8. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `Address already in use` | Port 5000 is taken | `GUIDANCE_PORT=5050 python app.py` |
| `ModuleNotFoundError: flask` | Dependencies not installed | activate the virtual environment, then `pip install -r requirements.txt` |
| Page loads but tables stay on "Loading…" | JavaScript blocked or API error | open the browser console; confirm `/api/state` returns 200 |
| Login says "Wrong email or password" | Wrong account or seeded DB missing | use the demo accounts above; reset `guidance.db` |
| Phone cannot reach the server | Server bound to localhost only | start with `GUIDANCE_HOST=0.0.0.0` |

---

## 9. Data and privacy

- All data stays on the machine running the app; nothing is sent to a third party.
- Passwords are stored as salted PBKDF2 hashes, never as plain text.
- Students can only read their own requests and notifications.
- Staff actions are recorded in the audit log with the actor's email.

For the graded demonstration, use the provided sample accounts and the 500-record dataset in
`data/sample_requests_500.csv`. Do not enter real student data into a demo machine.
