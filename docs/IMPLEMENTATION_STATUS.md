# Implementation Status — The Perfect System

This file answers one question honestly: **which of the 34 capabilities in
`PERFECT_SYSTEM_MASTER.md` actually exist in the code today?**

Legend: **Done** = wired, gated, testable, and covered by a test or a tool.
**Partial** = the core exists but a named part is missing. **Pending** = not built.

Last verified: 2026-12-12 · 124 automated tests · 46 smoke checks · restore drill and
dependency scan pass.

| # | Capability | Status | Where it lives | Proof |
|---|---|---|---|---|
| 1 | Confidential case notes with visibility levels | **Done** | `casework.py` `/api/cases/<ref>/notes` | `test_private_note_is_invisible_to_another_counselor` |
| 2 | Risk assessment and safety plan | **Done** | `/api/cases/<ref>/risk`; gate in `completion_blockers` | `test_p1_cannot_complete_without_a_risk_assessment` |
| 3 | Consent for release of information | **Done** | `/api/consents`, `/api/certificates/<serial>/share` | `test_share_requires_active_consent_and_revocation_blocks_it` |
| 4 | Referral closed-loop tracking | **Done** | `/api/cases/<ref>/referral`, `/referral/close` | `test_referral_must_be_closed_before_completion` |
| 5 | Caseload limits and supervision sign-off | **Partial** | Supervisor sign-off exists for P1 plans | No per-counselor caseload ceiling yet |
| 6 | Session outcome and satisfaction pulse | **Done** | `/api/pulse`, `/api/pulse/summary` | `test_pulse_opens_only_after_completion` |
| 7 | Mandated-reporting checklist | **Done** | `/api/cases/<ref>/mandated-report` | `test_high_risk_needs_a_mandated_report_checklist` |
| 8 | Guardian portal with scoped access | **Pending** | — | Not built |
| 9 | Minor consent and assent capture | **Partial** | `share-with-guardian` consent scope | No age check or assent timestamp |
| 10 | Emergency contact and pickup authorization | **Pending** | — | Not built |
| 11 | Consent withdrawal with downstream effects | **Done** | `/api/consents/<id>/revoke` | Revocation blocks sharing immediately |
| 12 | Fee schedule and payment recording | **Done** | `/api/fees`, `/api/payments` | `test_certificate_needs_payment_before_release` |
| 13 | Cashier reconciliation and remittance | **Done** | `/api/cashier/report` | `test_cashier_variance_needs_a_reason` |
| 14 | Refund and waiver workflow | **Done** | `/api/payments/<id>/refund`, waiver kind | `test_only_admin_can_refund`, `test_fee_waiver_releases_without_cash` |
| 15 | Certificate revocation and reissue | **Partial** | `/api/certificates/<serial>/revoke`, `/api/verify/<serial>` | Revocation done; reissue is a new issue, not a linked chain |
| 16 | Financial report per service and semester | **Done** | `/api/finance/report` | Live SQL aggregate |
| 17 | Group sessions and workshops | **Done** | `/api/groups`, `/join`, `/attendance` | `test_group_full_goes_to_the_waitlist` |
| 18 | Room and resource booking | **Done** | `/api/rooms/bookings` | `test_room_double_booking_is_refused` |
| 19 | Waitlist with automatic offer | **Done** | `/api/waitlist`, `/offer`, `/expire` | `test_waitlist_offer_then_expiry_moves_to_the_next` |
| 20 | Recurring appointments and series | **Partial** | `/api/series`, `/occurrence/<date>` | Audit only; occurrences are not materialized rows |
| 21 | Walk-in kiosk with printed queue ticket | **Done** | `/kiosk`, `/api/kiosk/ticket` | `test_kiosk_issues_a_ticket_without_a_session` |
| 22 | Security headers and CSP | **Done** | `after_request` in `app.py` | `test_security_headers_are_sent` |
| 23 | Dependency and secret scanning in CI | **Done** | `tools/dependency_scan.py` | Run: `RESULT: PASS` |
| 24 | Staging environment with anonymized data | **Pending** | — | Not built |
| 25 | Public status page and incident updates | **Done** | `/status`, `/api/status` | `test_status_page_state_is_admin_only` |
| 26 | Breach response runbook and notification log | **Pending** | — | Document not written |
| 27 | Privacy impact assessment and DPO contact | **Partial** | `/privacy`, `/api/privacy/me`, settings | Notice exists; no dated PIA document |
| 28 | Access log for viewing sensitive records | **Done** | `access_log`, `/api/access-log`, `/api/privacy/me` | `test_team_note_read_is_logged` |
| 29 | Restore drill with RPO and RTO proof | **Done** | `tools/restore_drill.py` | Measured RTO 1.4 s on the demo database |
| 30 | Single sign-on for staff | **Pending** | — | Not built; no identity provider in this environment |
| 31 | Duplicate identity detection and merge | **Done** | `/api/duplicates`, `/merge` | `test_admin_can_merge_duplicate_accounts` |
| 32 | Multi-campus and office scoping | **Done** | `users.campus`, `requests.campus` | `test_campus_scoping_hides_another_campus_request` |
| 33 | Alumni and graduated status | **Done** | `users.lifecycle`, `/api/admin/users/<id>/lifecycle` | `test_graduated_student_can_request_a_certificate_but_not_counselling` |
| 34 | Printable quick reference and sandbox | **Partial** | `/api/quick-reference`, `/api/sandbox/reset` | No printable cheat-sheet page yet |

## What the gates actually enforce

A request may move to `Completed` only when `completion_blockers()` returns an empty
list. Today that means:

- a P1 crisis case has a risk assessment **and** a named supervisor sign-off;
- high or imminent risk also has the mandated-reporting checklist;
- a referral has an outcome or a documented no-show.

A certificate may be issued only when `document_release_blockers()` is empty: the
request is `Completed`, and the fee is paid or waived. Sharing the certificate
outside the office also requires an active, unexpired release-of-information
consent.

## What is deliberately out of scope

- No diagnosis or automated clinical-risk decision. The tree classifies service
  urgency; a human makes every clinical judgement.
- No video counselling.
- No payment gateway; fees and receipts are recorded, not processed.
- No native mobile app.
- No SSO or guardian portal in this build — they need an identity provider and a
  product decision that the school has not made.

## Known demo limits

- The Vercel build still uses `/tmp` SQLite and reseeds on a cold start.
- No headless browser is available, so visual, keyboard, and dark-mode checks are
  manual. The automated proof is HTML rendering, JS syntax, API status codes, and
  the suites above.
- The 500-record dataset is synthetic.
