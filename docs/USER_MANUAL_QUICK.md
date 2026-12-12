# User Manual & Operational Guide

## Guidance Services • Student Requests, Counsellor Casework, Certificates, Guardian Access, and Admin

---

## 1. System Overview & Access Links

Student Guidance Services Management System supports guidance requests, digital queueing,
counselling casework, risk and referral tracking, certificate release, fee collection, guardian
access, approvals, and registrar integrations for CMDI Guidance Office operations
(Monday to Friday, 8:00 AM to 5:00 PM).

| Resource | Link / Address | Purpose |
|---|---|---|
| Live Web App | https://guidance-services.vercel.app/login | Access the login screen, demo accounts, and every role workflow. |
| Source Repository | https://github.com/clarix45/guidance-services | View source code, commit history, setup instructions, and tests. |
| Submission Links | https://github.com/clarix45/guidance-services/blob/main/docs/SUBMISSION_LINKS.pdf | One-page hand-in sheet with GitHub, Vercel, and demo accounts. |
| Architecture | docs/TECHNICAL_DOCUMENTATION.pdf, section 3 | Component diagram and module responsibilities. |

> The GitHub repository is private. Invite the instructor as a collaborator, or make the
> repository public before submitting.

## 2. Installation, Running Locally & Signing In

You can open the deployed application directly in a browser or run a local copy from the
repository for testing and development.

**Running Locally from Source**

1. Clone the repository: `git clone https://github.com/clarix45/guidance-services.git` and
   enter the project folder.
2. Create a virtual environment and install the dependencies in `requirements.txt`.
3. Start the server with `python app.py`, then open `http://127.0.0.1:5000`.
4. The SQLite database is created and seeded with the 500-record synthetic dataset on first run.

**Logging In & Demo Access**

1. Open the login page and choose a role account or type a short name (`student`, `counselor`,
   `admin`, `guardian`).
2. Staff accounts also need the office access code `2026`. Students and guardians use only
   their password.
3. If two-factor is enabled, enter the six-digit authenticator code.
4. Confirm the role in the sidebar before starting a workflow.

| Role | Login | Password | Code |
|---|---|---|---|
| Student | `student` | `student123` | - |
| Counselor | `counselor` | `counselor123` | `2026` |
| Admin | `admin` | `admin123` | `2026` |
| Guardian | `guardian` | `guardian123` | - |

> The Vercel demo uses `/tmp` SQLite and reseeds on a cold start. Run locally for the
> persistent copy.

## 3. Student Workflow: Request, Queue & Records

1. **Submit a request:** choose **New request**, select a service (counselling, good moral,
   enrollment certificate, referral, absence excuse), write the concern, and set the days to
   deadline. Tick the crisis flag only for an immediate safety concern.
2. **Save the queue number:** the confirmation shows a reference such as `GR-2026-0007` and a
   queue number such as `G-0007`. The triage path explains the priority.
3. **Track the status:** **My requests** shows Waiting, In Review, Scheduled, Completed, or
   Cancelled. Click a row for the timeline and the allowed next step.
4. **Read notifications:** the bell and ticker update every five seconds; no reload is needed.
5. **Open My records:** view certificates, release-of-information consents, and the log of who
   opened your record. Revoke a consent when sharing should stop.
6. **Complete the profile:** add a birthdate, phone, and emergency contacts. A student under 18
   needs guardian consent and assent before a counselling appointment can be scheduled.

## 4. Counsellor Workflow: Queue, Casework, Certificates & Payments

1. **Work the queue:** open **Queue** and press **Call next**. The priority heap is served
   before the routine FIFO lane, and the lobby monitor updates automatically.
2. **Open the case file:** click a row to see the status stepper, triage path, and timeline.
   Write a note marked **Team** or **Private**; only an administrator can mark a note
   **Supervisor**.
3. **Clear the gates:** a P1 crisis case needs a risk assessment and a supervisor sign-off;
   high or imminent risk also needs the mandated-reporting checklist; a referral needs an
   outcome. **Complete** is refused while any gate is open.
4. **Record money:** add a payment with the method and official receipt number, or a waiver
   with a note. A certificate cannot be released until the fee is paid or waived.
5. **Issue and verify:** issue a certificate with a serial, share it only with an active
   consent, verify it at `/verify`, and revoke or reissue with a reason when needed.
6. **Request approvals:** priority overrides, fee waivers, certificate release, and scholarship
   endorsements go to an administrator through **Approvals**.

## 5. Admin, Guardian & Integrations

**Administrator.** Open **Approvals** to decide requests, **Certificates** to preview and issue
up to 100 at once, **Users** to create accounts, change roles, set a campus, mint a reset link,
or deactivate an account, and **Settings** to change branding, office hours, SLA, and fees.
**Integrations** manages scoped API keys, signed webhooks, and the delivery log; **Outbox**
shows queued email and SMS.

**Guardian.** A linked guardian signs in at `/guardian` and sees appointments, released
documents, and office notices only. Notes, referrals, and messages are never exposed.

**Public pages.** `/monitor` shows the queue number being served and the next five without
names; `/verify` checks a certificate serial; `/kiosk` issues a walk-in queue number.

## 6. Troubleshooting Common Issues

| Issue Encountered | Recommended Check or Action |
|---|---|
| Staff cannot sign in | Check the office code `2026`; five failed attempts lock the account for 15 minutes. Use **Forgot password** or ask an admin for a reset link. |
| Complete button is refused | Open the case file and read the red blockers: risk plan, supervisor sign-off, mandated report, or referral outcome. |
| Certificate will not issue | Confirm the request is Completed and the fee is paid or waived; check that no valid certificate already exists. |
| Guardian sees no student | Confirm the guardian link is active, then check the student account is the intended one. |
| Sharing is blocked | A release-of-information consent is missing, expired, or revoked. Record a new consent first. |
| Vercel page is slow or data resets | The hosted demo uses `/tmp` SQLite and may reseed on a cold start; wait a few seconds or run locally. |
| Kiosk returns `429` | Too many tickets from one device; wait ten minutes or ask the counter. |
| Two-factor code is lost | Use the current authenticator code to disable 2FA; if unavailable, ask an administrator for account recovery. |
