# FindIt hardening and verification

## Summary

- Added Ruff/Mypy/coverage tooling and backend quality gates in CI.
- Fixed logout so active access tokens are revoked along with refresh-token
  families; added regression coverage.
- Added SMTP email verification delivery and stricter production configuration.
- Hardened S3 configuration and removed silent local-disk fallback.
- Disabled external LLM evaluation until private claim data can be reliably
  redacted.
- Reduced audit-log exposure, added readiness/request-ID logging, and tightened
  Docker runtime users/image tags and health checks.
- Updated setup, security, and production-readiness documentation.

## Validation

- Backend: **24 tests passed**, **80% coverage** (85% goal not reached).
- Ruff, format check, Mypy, Bandit, and Python dependency audit passed.
- Frontend lint, TypeScript, production build, and npm audit passed; npm audit
  reported zero vulnerabilities.
- Compose/CI YAML parsed; a common-credential-format scan found no matches in
  the working tree or reachable Git history.

## Limitations

- Docker, PostgreSQL/PostGIS/pgvector, Redis/Celery, MinIO, and ClamAV were not
  tested because Docker is unavailable.
- Gitleaks could not run locally because Windows Application Control blocked
  installation of its Go executable. CI includes Gitleaks.
- Playwright end-to-end flows and screenshots are not implemented or verified;
  the frontend remains generic API-operation screens.
- No phone OTP delivery or user-facing email-code resend flow; external LLM
  verification remains disabled. Audit records retain linkable internal IDs.
- MinIO is pinned for local integration only; its upstream community
  repositories were archived in 2026.
- The 85% backend coverage goal remains unmet. The repository owner must set
  `main` as the GitHub default branch, enable branch protection, and open/review
  this PR.

## Branch

`feature/complete-findit`
