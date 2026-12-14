# FindIt hardening checkpoint

## Repository setup

- Current branch: `feature/complete-findit`; requested Git author is configured.
- `main` exists on `origin` at `eab22e0`, and is an ancestor of the feature
  branch. The remote still reports `feature/complete-findit` as its default;
  an authenticated settings interface is unavailable, so the owner must select
  `main` in GitHub Settings.
- Protected runtime paths (`.env`, `.dev_runtime_keys.json`, databases, and
  `private_uploads/`) are ignored and untracked. No common credential-format
  matches were found by the local working-tree/reachable-history scan.
- `backend/frontend` was confirmed identical to the root `frontend` and removed
  during the original audit.

## Work completed in this continuation

- Added Ruff formatting/linting, Mypy, coverage, dev dependencies, and
  pre-commit configuration. Reformatted/fixed backend findings and fixed
  several concrete authorization, token, matching, and storage defects.
- Logout now revokes the active access-token JTI and refresh-token family.
- Added SMTP verification delivery, with production configuration validation
  and mocked adapter tests. Provider failure is explicit and occurs before
  account creation.
- S3 configuration now validates bucket/credential pairs, passes optional
  static credentials, and cannot silently fall back to local disk.
- External LLM verification is disabled (`FINDIT_LLM_PROVIDER=none` only)
  until private claim text can be safely redacted.
- Audit entries omit IP/user-agent and arbitrary free-form metadata; a small
  counter allow-list remains. Internal actor/resource identifiers remain
  linkable and must be treated as pseudonymous personal data.
- Added `/ready`, request-ID validation and structured request completion
  fields; tightened Dockerfiles to non-root users and pinned runtime image
  tags, corrected S3 variable names, and added API/frontend health checks.
- Updated README, security notes, environment example, CI, and this checkpoint.

## Files changed

- Tooling/configuration: `.gitignore`, `.pre-commit-config.yaml`,
  `pyproject.toml`, `backend/requirements-dev.txt`, `.github/workflows/ci.yml`.
- Backend: auth/dependencies, config/container/email/storage/middleware,
  database/main, audit/auth/admin/chat/embedding/matching/report/verification
  services, and focused tests.
- Delivery/docs: Dockerfiles, `docker-compose.yml`, `.env.example`, README,
  `docs/SECURITY.md`, `PR_DESCRIPTION.md`, and `PROGRESS.md`.

## Validation results

- Backend: `python -m pytest -q backend/tests --cov=backend/app
  --cov-report=term:skip-covered` — **24 passed**, **80% coverage**
  (2,947 statements; 584 missed). The requested 85% coverage target is not met.
- `python -m ruff check backend`, `python -m ruff format --check backend`,
  `python -m mypy backend/app` — passed.
- `python -m bandit -r backend/app -q` — passed with narrow inline suppressions
  for OAuth bearer type, allow-listed SQL identifiers, and offline-only model
  loading.
- `python -m pip_audit -r backend/requirements.txt` — no known vulnerabilities.
- Frontend `npm run lint`, `npx tsc --noEmit`, `npm run build`, and
  `npm audit --audit-level=high` — passed; zero npm advisories.
- Compose YAML parses. No common credential-format matches found in the
  working tree or reachable Git history. Runtime secret/database/upload paths
  are untracked.

## Known issues and unverified checks

- Docker is unavailable, so image builds, Compose health, PostgreSQL/PostGIS/
  pgvector, Redis/Celery execution, MinIO, and ClamAV were not exercised.
- The Gitleaks pre-commit hook could not install/run: Windows Application
  Control blocked its Go executable. The regex scan is only a partial
  substitute, not a full Gitleaks scan. CI is configured to run Gitleaks.
- Playwright is not configured and the current frontend uses generic API
  operation screens; end-to-end account-to-handover/admin flows, screenshots,
  and mobile/keyboard checks have not been performed.
- SMTP delivery is implemented; phone OTP delivery and a user-facing
  verification-code resend flow remain absent. External LLM evaluation is
  intentionally disabled.
- Coverage remains below target. PostgreSQL migration execution and schema
  parity are unverified. MinIO community repositories were archived in 2026;
  the pinned Compose MinIO service is for local integration only, not a
  production recommendation.
- The existing feature branch contains application history based on `main`;
  this continuation has not yet been committed or pushed. No PR exists.

## Next steps

1. Complete staged secret review, commit the validated hardening changes on
   `feature/complete-findit`, and push normally after final checks.
2. Expand tests toward 85% and add Playwright user-flow tests when browser/
   infrastructure support is available.
3. Verify Docker/PostgreSQL/Redis/S3 adapters in an environment with Docker;
   apply and test migrations before production use.
4. Repository owner: set `main` as default, enable branch protection, and open
   a PR using `PR_DESCRIPTION.md`.
