# Student Guidance Services

**Guidance Services Management System**
BSIS - Data Structures and Algorithms | AY 2025-2026 / 2026-2027
Card-MRI Development Institute, Inc. (CMDI)

## 1. Source Code Repository (with full commit history)

GitHub repository
https://github.com/clarix45/guidance-services

README with setup instructions
https://github.com/clarix45/guidance-services/blob/main/README.md

Commit history
https://github.com/clarix45/guidance-services/commits/main

> Branch `main`. The repository is **private**: invite the instructor as a collaborator,
> or make it public before submitting.

## 2. Live Deployed App

Login page
https://guidance-services.vercel.app/login

Public lobby monitor
https://guidance-services.vercel.app/monitor

Certificate verification
https://guidance-services.vercel.app/verify

Walk-in kiosk
https://guidance-services.vercel.app/kiosk

System status
https://guidance-services.vercel.app/status

Demo accounts (synthetic data only; staff accounts also need office code `2026`):

| Role | Login | Password | Code |
|---|---|---|---|
| Student | `student` | `student123` | - |
| Counselor | `counselor` | `counselor123` | `2026` |
| Admin | `admin` | `admin123` | `2026` |
| Guardian | `guardian` | `guardian123` | - |

> The Vercel demo uses `/tmp` SQLite and reseeds on a cold start. Run locally for the
> persistent copy; both use the same 500-record synthetic dataset.

## 3. Architecture Diagram

```
Browser: student / counselor / admin / guardian
                     |
                     v
Flask routes (app.py) - role gates, CSRF, security headers
        |                  |                   |
        v                  v                   v
accounts / authx     casework            comms / approvals
profile, guardian,   notes, risk,        integrations, outbox,
2FA, reset, lockout  referral, consent,  API keys, webhooks
                     money, certificates
        \                  |                   /
         \                 v                  /
          dsa_core + decision_tree
          FIFO, hash table, min-heap, merge sort, triage
                           |
                           v
          SQLite guidance.db + audit_log + access_log
```

Full diagram and module responsibilities: `docs/TECHNICAL_DOCUMENTATION.pdf`, section 3.

## 4. Quick Start (run locally)

```bash
git clone https://github.com/clarix45/guidance-services.git
cd guidance-services
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Then open <http://127.0.0.1:5000>. The SQLite file is created and seeded on first run.

## 5. Documentation, Tests, and Quality

Technical documentation (15 pp), user manual (10 pp), demo script (4 pp), and 15
presentation slides are in `docs/`. The suite is **198 tests + 77 smoke checks**, with
accessibility, PWA, dependency, restore, synthetic, and load tools in `tools/`.

```bash
python tests/test_api.py
python tests/test_casework.py
python tests/test_accounts.py
python tools/smoke.py
python tools/a11y_check.py
python tools/pwa_check.py
python tools/load_test.py
```
