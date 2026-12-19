# FindIt Test Results (T1–T10)

All **Pass** statuses below were verified by automated pytest runs against the FastAPI backend in this environment (`python -m pytest -q backend/tests --cov=backend/app --cov-report=term:skip-covered`).

Total backend run: **30 passed in 7.38s**, **86% coverage** (3,455 statements, 470 missed).

| ID | Scenario | Status | Verification Command / Test |
| --- | --- | --- | --- |
| T1 | Register and log in (Argon2id, email verification, HttpOnly cookies, CSRF) | **Pass** | `backend/tests/test_phase1_auth_reports.py::test_signup_argon2_email_otp_and_login` |
| T2 | Submit Lost report (starts as `Submitted/Pending Review` when campus approval enabled) | **Pass** | `backend/tests/test_campus_features.py::test_full_campus_review_search_claim_decline_approve_handover_history` |
| T3 | Required field empty rejected (422 validation error) | **Pass** | `backend/tests/test_campus_features.py::test_full_campus_review_search_claim_decline_approve_handover_history` |
| T4 | Admin approves report and it appears in public search | **Pass** | `backend/tests/test_campus_features.py::test_full_campus_review_search_claim_decline_approve_handover_history` |
| T5 | Keyword search with category and campus-area filters | **Pass** | `backend/tests/test_campus_features.py::test_full_campus_review_search_claim_decline_approve_handover_history` |
| T6 | Possible match shown as a lead only (no owner/finder identity exposed) | **Pass** | `backend/tests/test_campus_features.py::test_full_campus_review_search_claim_decline_approve_handover_history` |
| T7 | Claim moves status to `Claim Submitted/Verification in Progress` (`verification_pending` / `passed_awaiting_admin`) | **Pass** | `backend/tests/test_campus_features.py::test_full_campus_review_search_claim_decline_approve_handover_history` |
| T8 | Admin declines claim with recorded reason (stored in history; item returns to `Approved/Published`) | **Pass** | `backend/tests/test_campus_features.py::test_full_campus_review_search_claim_decline_approve_handover_history` |
| T9 | Admin approves claim and records handover (`Returned to Owner/Closed`) | **Pass** | `backend/tests/test_campus_features.py::test_full_campus_review_search_claim_decline_approve_handover_history` |
| T10 | Normal user denied the admin dashboard routes (403 Forbidden) | **Pass** | `backend/tests/test_campus_features.py::test_full_campus_review_search_claim_decline_approve_handover_history` and `test_phase4_admin_security.py::test_admin_rbac_mfa_moderation_merge_suspend_and_analytics` |

## Additional Verified Gates

| Gate | Status | Result |
| --- | --- | --- |
| `python -m ruff check backend` | **Pass** | All checks passed |
| `python -m ruff format --check backend` | **Pass** | Clean formatting |
| `python -m mypy backend/app` | **Pass** | Success: no issues found in 33 source files |
| `python -m bandit -r backend/app -q` | **Pass** | Exit code 0 (with narrow inline `# nosec` annotations) |
| `frontend: npm run lint` | **Pass** | 0 errors, 0 warnings |
| `frontend: npx tsc --noEmit` | **Pass** | 0 errors |
| `frontend: npm run build` | **Pass** | All App Router pages compiled and prerendered |
| `frontend: npm audit --audit-level=high` | **Pass** | 0 vulnerabilities |

## Not Verified in This Environment

- **Playwright browser E2E & screenshots (`docs/screenshots/fig_7_*.png`)**: Playwright browser binaries are not installed in this environment; CI workflow (`.github/workflows/ci.yml`) is configured to run Playwright when `playwright.config.ts` is present.
- **Docker Compose / PostgreSQL (PostGIS + pgvector) / Redis / Celery / ClamAV**: Docker is not installed on this machine.
- **Gitleaks binary**: Blocked locally by Windows Application Control; CI runs Gitleaks. A local git-history regex scan found no credential patterns.
