# FindIt Architecture

FindIt is a privacy-preserving community Lost & Found recovery network built with a Next.js App Router frontend and a FastAPI + PostgreSQL (PostGIS + pgvector) / SQLite backend.

## Core Subsystems

1. **Authentication & RBAC (`backend/app/api/auth.py`, `dependencies.py`)**:
   - Argon2id password hashing, TOTP MFA (required for `admin` and `police`), rotating opaque refresh tokens, HttpOnly `SameSite=Strict` cookies, and signed double-submit CSRF tokens (`X-CSRF-Token`).
   - Deny-by-default roles: `user`, `venue`, `police`, `moderator`, `admin`.
2. **Reports & Media (`backend/app/api/reports.py`, `report_service.py`)**:
   - Lost Reports (publicly searchable with fuzzed coordinates unless at a verified venue) and Found Reports (strictly private — `GET /api/v1/reports/found/public` and `report_type=found` nearby search return `403 Forbidden`).
   - Guest Found Reports (`POST /api/v1/reports/found/guest`) with AES-256-GCM encrypted contact details and email OTP verification.
   - Image pipeline strips EXIF/GPS metadata, checks magic bytes, runs ClamAV in production, and serves private files via HMAC-signed expiring URLs.
3. **MatchMind (`backend/app/services/matching.py`, `matchmind.py`)**:
   - Hard filters (category, non-self, `found_at >= lost_at`, Haversine distance) + weighted text, image, location, time, and attribute scoring.
   - Ships a local pure-Python logistic ranker (`matchmind_model_v1.json`) and logs non-PII numeric feedback for retraining. Matches are advisory leads only.
4. **PoliceLink (`backend/app/services/policelink_service.py`, `api/policelink.py`)**:
   - Every valid Lost Report automatically receives a `PL-...` routing record assigned to the nearest active jurisdiction. Defaults honestly to `manual_fallback` (`pending_manual_submission`) until an authorised officer confirms receipt.
5. **SafeCustody (`backend/app/api/safecustody.py`)**:
   - Authorised drop-off centre discovery, finder deposit declarations (`officially_confirmed=False`), and venue-isolated / MFA-gated staff confirmation.
6. **TrustGuard (`backend/app/services/trustguard.py`, `audit.py`, `core/crypto.py`)**:
   - AES-256-GCM envelope encryption for private proofs and chat messages, SHA-256 hash-chained append-only `audit_logs`, Ed25519 signed `audit_checkpoints`, and PostgreSQL Row-Level Security (RLS).
7. **RAG Recovery Assistant (`backend/app/api/assistant.py`)**:
   - Read-only policy & workflow retrieval with email/phone PII redaction and prompt-injection blocking.
