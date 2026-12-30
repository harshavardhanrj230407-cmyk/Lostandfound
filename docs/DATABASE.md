# FindIt Database & Migrations

- **Production**: PostgreSQL 16 with `pgcrypto`, `postgis`, and `vector` (`pgvector`) extensions.
- **Local Dev / Test**: SQLite 3 with WAL mode, `PRAGMA foreign_keys = ON`, and append-only triggers on `audit_logs`.

## Migrations (`db/migrations/`)

Run idempotently via `python backend/scripts/run_migrations.py` (automatically skips `*_down.sql` rollback files and records applied versions in `schema_migrations`):

1. `001_initial_schema.sql`: Users, refresh tokens, OTP challenges, reports, images, private proofs, matches, claims, verification attempts, encrypted chat, handover codes, ratings, flags, notifications, append-only `audit_logs`.
2. `002_campus_features.sql`: Categories, campus locations, `report_status_history`.
3. `003_public_platform.sql`: Regions (`bengaluru`), localities, `venues`, `venue_staff`, `venue_verification_history`, `venue_inventory`, `venue` role.
4. `004_matching_notifications.sql`: Match strength labels, human review state, `notification_preferences`.
5. `005_report_lifecycle.sql`: Canonical report lifecycle statuses.
6. `006_roles_guest_i18n.sql`: `police` role, `preferred_language` (`en`/`kn`/`hi`), `hospital`/`airport` venue types, `password_reset_tokens`, `guest_found_reports`.
7. `007_policelink.sql`: `police_jurisdictions`, `police_officers`, `police_routings`, `police_routing_events`.
8. `008_matchmind_models.sql`: `matches.model_version`, `matchmind_model_versions`, `matchmind_feedback`.
9. `009_safecustody.sql`: `custody_records`, `custody_events`.
10. `010_trustguard_rls_checkpoints.sql`: `audit_checkpoints` and PostgreSQL RLS policies.
11. `011_rag_audit.sql`: `rag_retrieval_logs`.
12. `012_advanced_qr_kiosk.sql`: `recovery_stations`.
13. `013_postgres_seed_and_pilot_tables.sql`: `pilot_feedback`, `anonymous_survey_responses`, and 4 demo Bengaluru `police_jurisdictions`.
14. `014_security_hardening.sql`: `custody_records.venue_id` binding and RLS policies on `private_proofs` and `chat_messages`.

## Atomic Transactions & RLS Context

Use `db.transaction(rls_user_id=..., rls_role=...)` for multi-table writes (`custody_records` + `custody_events`, `confirm_handover`, etc.). On PostgreSQL, `set_config('app.current_user_id', ..., true)` and `set_config('app.current_user_role', ..., true)` scope RLS policies to the current transaction.
