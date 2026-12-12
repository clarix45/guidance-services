# Privacy Impact Assessment

**System:** Student Guidance Services Management System
**Version:** 2026.1 · **Assessment date:** 2026-12-12 · **Review due:** 2027-12-12
**Owner:** Data Protection Officer, `dpo@guidance.edu`
**Participants:** Guidance head, school IT, one student representative

## 1. What is collected and why

| Data | Purpose | Lawful basis | Who sees it | Retention |
|---|---|---|---|---|
| Name, school email, student ID, program, year level | Identify the student and route a request | School service delivery | The student, guidance staff | 5 years after graduation |
| Request, concern, schedule, status | Run the queue and appointments | Service delivery | The student, assigned staff, guardian (appointments only) | 5 years |
| Case notes with visibility level | Continuity of care | Legitimate guidance function | Author; team; supervisor as marked | 5 years, restricted |
| Risk assessment and safety plan | Keep the student safe | Vital interest / safety | Assigned counselor, supervisor, admin | 5 years, restricted |
| Referral and mandated-reporting records | Close the loop, meet reporting duties | Legal duty / safety | Assigned counselor, supervisor, admin | 5 years, restricted |
| Consent and assent records | Prove authority to release information | Consent | The student, staff, auditor | 5 years after expiry |
| Fees, payments, receipts | Account for money | Contract / school finance | Cashier, admin, the student (own rows) | 7 years |
| Access log | Prove who read a sensitive record | Accountability | The student (own reads), admin | 5 years |

No national ID, biometric, health diagnosis, or payment-card data is collected.

## 2. Necessity and proportionality

- Each field is required by a named workflow. The profile form asks for a birthdate only
  because a minor needs guardian consent before counselling; a student may leave it blank
  and is then treated as an adult for scheduling.
- Free-text concerns are optional beyond one sentence and are never shown to a guardian.
- The guardian portal is deliberately narrow: appointments, released documents, and office
  notices. It has no route to notes, referrals, or messages.
- Fees are recorded, not processed. No card number touches this system.

## 3. Risks and controls

| Risk | Likelihood | Impact | Control |
|---|---|---|---|
| Another student reads a record | Low | High | Role-scoped queries plus an ownership check on every read |
| A counselor reads a private note | Low | High | Visibility filter in the API and a read log for team notes |
| A guardian reads clinical notes | Low | High | No guardian route to notes; overview selects a fixed column list |
| An unpaid certificate is released | Medium | Medium | Server-side fee gate before issue |
| A document leaves the office without consent | Medium | High | Active, unexpired consent required on the share route |
| A merged or graduated account keeps working | Medium | Medium | The user row is re-read on every request |
| A stale SSO assertion is replayed | Low | High | 5-minute freshness window and constant-time HMAC check |
| Backup loss | Low | High | Restore drill with measured RTO; RPO target 24 hours |
| Silent bulk export | Medium | Medium | Every export writes a ledger row with a file hash and filters |

Residual risk after controls: **low**, with one open item — the staging deployment uses an
anonymized copy but is not yet a separate always-on environment.

## 4. Data subject rights

- **Access:** My records shows certificates, consents, and every read of the student's
  record.
- **Withdrawal:** a consent can be revoked in My records; sharing stops on the next request.
- **Correction:** requested through the office; every change writes an audit row.
- **Complaint:** the DPO contact is printed on the privacy centre page.

## 5. Change trigger

This assessment is reviewed when a new field, integration, or audience is added — for
example, a real payment gateway, a video-counselling link, or a registrar roster feed.

Signed: Guidance Head · Data Protection Officer · 2026-12-12
