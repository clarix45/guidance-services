# Breach Response Runbook

Version 1.0 · Effective 2026-12-12 · Owner: Data Protection Officer
Review: 2027-12-12

This runbook is the written procedure behind the `security_incidents` log and the
`/api/security/runbook` endpoint. It applies to any suspected loss, unauthorized
disclosure, or unauthorised access involving student records.

## 1. Detect (0–15 minutes)

1. Confirm the signal: a security event, a failed-login burst, a staff report, or a
   monitor failure.
2. Open an incident row: `POST /api/security/incidents` with `stage: "detect"`, the owner,
   and the facts known at that moment.
3. Quote the incident id in every message. Do not paste student names into the ticket.
4. Preserve evidence: copy the database and the access log before changing anything.

## 2. Contain (within 1 hour)

1. Disable the affected account (`lifecycle: "withdrawn"` or a password reset).
2. Rotate the exposed credential. For the SSO bridge, replace `GUIDANCE_SSO_SECRET` and
   redeploy; every old assertion becomes invalid immediately.
3. Block the source at the proxy. Do not add application-level blocks that hide the event.
4. Keep the evidence copy read-only.

## 3. Assess (within 24 hours)

1. List exactly which records and which students were exposed. Use `access_log` and
   `audit_log`, not memory.
2. Decide whether the incident is notifiable under the privacy notice and the school's
   policy. Record the decision even when it is "not notifiable".
3. Ask the DPO to sign the assessment. Two people must agree before notification is
   skipped.

## 4. Notify (within 72 hours)

1. Notify the school authority. Where required, notify the affected students.
2. State the facts known at the time, what the student should do, and a contact.
3. Never name other students in a notice.
4. Record who was notified and when in the incident row (`stage: "notify"`).

## 5. Review (within 14 days)

1. Write what failed and which control would have caught it.
2. Add a regression test, a monitor, or a gate **before** closing the incident.
3. Close the row with `stage: "closed"` and the review date.

## Roles

| Role | Owns |
|---|---|
| On-call administrator | Detect, contain, evidence preservation |
| Data Protection Officer | Assessment, notification, regulator contact |
| Guidance head | Review, corrective action, sign-off |

## Evidence to keep

- the incident rows (`security_incidents`)
- the access log for the affected records
- the audit trail of account changes
- the restore-drill result, if recovery was needed
- the notification text and the list of recipients

## Tabletop check

Once a semester, run a tabletop exercise: pick one synthetic disclosure, walk all five
stages, and confirm every stage has a named owner and a timestamp. A stage without an
owner is an open defect, not a documentation gap.
