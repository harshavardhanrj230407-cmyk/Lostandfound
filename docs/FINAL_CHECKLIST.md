# FindIt Final Milestone Checklist & Human Action Items

## Milestone Status (11-Step Upgrade)

| Step | Milestone | Branch | Status |
|---|---|---|---|
| 1 | Enforce Private Found Reports (Rule 2) & canonical lifecycle (`005`) | `feature/m1-private-found-cleanup` | Merged (PR #10) |
| 2 | Police role, hospital/airport venues, password reset, guest found reports, `en`/`kn`/`hi` i18n (`006`) | `feature/m2-accounts-i18n` | Merged (PR #11) |
| 3 | PoliceLink mandatory lost-report routing, jurisdiction scoping, MFA, `/police` (`007`) | `feature/m3-policelink` | Merged (PR #12) |
| 4 | MatchMind local logistic ranker, model versioning, non-PII feedback (`008`) | `feature/m4-matchmind-text` | Merged (PR #13) |
| 5 | Advisory claim risk scoring, duplicate claimants, dispute resolution | `feature/m5-verification-hardening` | Merged (PR #14) |
| 6 | SafeCustody drop-off centres, honest deposit declarations, `/custody` (`009`) | `feature/m6-safecustody` | Merged (PR #15) |
| 7 | TrustGuard PostgreSQL RLS & Ed25519 signed audit checkpoints (`010`) | `feature/m7-trustguard` | Merged (PR #16) |
| 8 | RAG Recovery Assistant (PII-redacted, injection guard, `/assistant`) (`011`) | `feature/m8-image-ai-rag` | Open PR #17 — merge & resolve `main.py` import if needed |
| 9 | Organisation & Recovery Network analytics API | `feature/m9-org-network` | Merged (PR #18) |
| 10 | Staging & pilot readiness checklist (this document) | `feature/m10-m11-pilot-advanced` | Current PR |
| 11 | Privacy-preserving hotspots, QR/kiosk stations, Evidence Integrity Passport (`012`) | `feature/m10-m11-pilot-advanced` | Current PR |

## What Still Requires a Human Before Public Launch

1. **Merge open PRs**: Merge PR #17 (`feature/m8-image-ai-rag`) and the current Step 10/11 PR into `main`.
2. **Live Docker & PostgreSQL 16 verification**: Run `docker compose up --build` on a host with Docker, apply migrations `001` through `012` on PostgreSQL with PostGIS + pgvector, test RLS policies (`010`), and verify Redis + Celery workers.
3. **Production secrets & cloud services**: Provision managed PostgreSQL, Redis, S3-compatible private bucket, SMTP email provider, Cloudflare Turnstile/reCAPTCHA, and ClamAV. Validate `.env.production` with `backend/scripts/validate_prod_env.py` (never commit secrets).
4. **Legal review**: Have counsel review `docs/PRIVACY_NOTICE.md`, `docs/TERMS.md`, DPDP Act consent copy, and retention rules (default 90 days).
5. **Real-world partnerships**: Obtain official approvals/MOUs before onboarding real police desks, railway/metro stations, malls, hospitals, or colleges.
6. **Survey & Bengaluru pilot**: Collect real respondent CSVs with `docs/SURVEY.md` (analyze via `backend/scripts/analyze_survey.py`) and run the controlled pilot per `docs/PILOT_PLAN.md` using real metrics only.
7. **Dependency cleanup**: Remove temporary `--ignore-vuln CVE-2026-137940` from `.github/workflows/ci.yml` once a patched `pillow` release ships on PyPI.
