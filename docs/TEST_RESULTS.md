# FindIt Test Results (T1–T10)

All **Pass** results below were executed and verified on **2026-12-19** against the real backend and frontend in this environment.

- **Backend pytest**: `python -m pytest -q backend/tests --cov=backend/app --cov-report=term:skip-covered` — **32 passed in 10.24s**, **86% coverage** (3,455 statements, 469 missed).
- **Playwright E2E**: `npx playwright test` (signed Google Chrome, `desktop` 1280×800 and `mobile` 375×812) — **2 passed in 18.5s**.

| ID | Scenario | Status | Exact Test Name / Command | Date |
| --- | --- | --- | --- | --- |
| T1 | Register and log in (Argon2id, email verification, HttpOnly cookies, CSRF, no tokens in `localStorage`/`sessionStorage`) | **Pass** | `backend/tests/test_phase1_auth_reports.py::test_signup_argon2_email_otp_and_login`; `frontend/e2e/findit.spec.ts` (desktop & mobile) | 2026-12-19 |
| T2 | Submit Lost report (starts as `Submitted/Pending Review`) | **Pass** | `backend/tests/test_campus_features.py::test_full_campus_review_search_claim_decline_approve_handover_history`; `frontend/e2e/findit.spec.ts` (desktop & mobile) | 2026-12-19 |
| T3 | Required field empty rejected (422 backend / inline alert frontend) | **Pass** | `backend/tests/test_campus_features.py::test_full_campus_review_search_claim_decline_approve_handover_history`; `frontend/e2e/findit.spec.ts` (desktop & mobile) | 2026-12-19 |
| T4 | Admin approves report and it appears in public search | **Pass** | `backend/tests/test_campus_features.py::test_full_campus_review_search_claim_decline_approve_handover_history`; `frontend/e2e/findit.spec.ts` (desktop & mobile) | 2026-12-19 |
| T5 | Keyword search with category and campus-area filters | **Pass** | `backend/tests/test_campus_features.py::test_full_campus_review_search_claim_decline_approve_handover_history`; `frontend/e2e/findit.spec.ts` (desktop & mobile) | 2026-12-19 |
| T6 | Possible match shown as a lead only (no owner/finder identity exposed) | **Pass** | `backend/tests/test_campus_features.py::test_full_campus_review_search_claim_decline_approve_handover_history`; `frontend/e2e/findit.spec.ts` (desktop & mobile) | 2026-12-19 |
| T7 | Claim moves status to `Claim Submitted/Verification in Progress` (pass & 3-failure lockout verified) | **Pass** | `backend/tests/test_campus_features.py::test_full_campus_review_search_claim_decline_approve_handover_history`; `test_phase3_verification_chat_handover.py::test_verification_3_attempt_lockout_and_idor`; `frontend/e2e/findit.spec.ts` (desktop) | 2026-12-19 |
| T8 | Admin declines claim with recorded reason (stored in history; item returns to `Approved/Published`) | **Pass** | `backend/tests/test_campus_features.py::test_full_campus_review_search_claim_decline_approve_handover_history`; `frontend/e2e/findit.spec.ts` (desktop) | 2026-12-19 |
| T9 | Admin approves claim and records handover (`Returned to Owner/Closed`) | **Pass** | `backend/tests/test_campus_features.py::test_full_campus_review_search_claim_decline_approve_handover_history`; `frontend/e2e/findit.spec.ts` (desktop) | 2026-12-19 |
| T10 | Normal user denied the admin dashboard (403 Forbidden / `Access denied`) | **Pass** | `backend/tests/test_campus_features.py::test_full_campus_review_search_claim_decline_approve_handover_history`; `frontend/e2e/findit.spec.ts` (desktop & mobile) | 2026-12-19 |

## Additional Verified Gates (2026-12-19)

| Gate | Status | Result |
| --- | --- | --- |
| `python -m ruff format --check backend` | **Pass** | Formatted cleanly (after formatting `backend/scripts/seed_dev.py`) |
| `python -m ruff check backend` | **Pass** | All checks passed |
| `python -m mypy backend/app` | **Pass** | Success: no issues found in 33 source files |
| `python -m bandit -r backend/app -q` | **Pass** | Exit code 0 (narrow inline `# nosec` annotations) |
| `python -m pytest -q backend/tests --cov=backend/app` | **Pass** | **32 passed**, **86% coverage** |
| `frontend: npm run lint` | **Pass** | 0 errors, 0 warnings |
| `frontend: npx tsc --noEmit` | **Pass** | 0 errors (after clearing stale `.next/types/`) |
| `frontend: npm run build` | **Pass** | All 15 routes built cleanly |
| `frontend: npm audit --audit-level=high` | **Pass** | 0 vulnerabilities |
| `frontend: npx playwright test` | **Pass** | **2 passed** (`desktop` 1280×800 & `mobile` 375×812), 14 screenshots saved to `docs/screenshots/` |

## Captured Screenshots (`docs/screenshots/`)

- `fig_7_3_register_login.png` / `fig_7_3_register_login_mobile.png`
- `fig_7_4_report_submission.png` / `fig_7_4_report_submission_mobile.png`
- `fig_7_5_search_filters.png` / `fig_7_5_search_filters_mobile.png`
- `fig_7_6_possible_match.png` / `fig_7_6_possible_match_mobile.png`
- `fig_7_7_claim_form.png` / `fig_7_7_claim_form_mobile.png`
- `fig_7_8_admin_dashboard.png` / `fig_7_8_admin_dashboard_mobile.png`
- `fig_7_9_status_history.png` / `fig_7_9_status_history_mobile.png`

Visually inspected `fig_7_3_register_login.png`, `fig_7_5_search_filters.png`, `fig_7_6_possible_match.png`, `fig_7_8_admin_dashboard.png`, and `fig_7_9_status_history_mobile.png` — all render cleanly with seeded `@example.test` demo data and no secrets.

## Not Verified in This Environment

- **Docker Compose / PostgreSQL (PostGIS + pgvector) / Redis / Celery / ClamAV**: Docker is not installed on this machine. `db/Dockerfile`, `backend/Dockerfile`, `frontend/Dockerfile`, and `docker-compose.yml` were reviewed; `db/Dockerfile` was fixed to also copy `migrations/002_campus_features.sql`.
- **Gitleaks binary**: Blocked locally by Windows Application Control; `.gitleaks.toml` and `.github/workflows/ci.yml` are configured for CI.
- **Playwright downloaded `chrome-headless-shell.exe`**: Blocked locally by Windows Application Control; local runs use system-installed signed Google Chrome (`channel: "chrome"`), while CI uses Playwright's bundled Chromium.
