FROM postgis/postgis:16-3.4

RUN apt-get update \
    && apt-get install -y --no-install-recommends postgresql-16-pgvector \
    && rm -rf /var/lib/apt/lists/*

COPY migrations/001_initial_schema.sql /docker-entrypoint-initdb.d/001_initial_schema.sql
COPY migrations/002_campus_features.sql /docker-entrypoint-initdb.d/002_campus_features.sql
COPY migrations/003_public_platform.sql /docker-entrypoint-initdb.d/003_public_platform.sql
COPY migrations/004_matching_notifications.sql /docker-entrypoint-initdb.d/004_matching_notifications.sql
COPY migrations/005_report_lifecycle.sql /docker-entrypoint-initdb.d/005_report_lifecycle.sql
COPY migrations/006_roles_guest_i18n.sql /docker-entrypoint-initdb.d/006_roles_guest_i18n.sql
COPY migrations/007_policelink.sql /docker-entrypoint-initdb.d/007_policelink.sql
COPY migrations/008_matchmind_models.sql /docker-entrypoint-initdb.d/008_matchmind_models.sql
COPY migrations/009_safecustody.sql /docker-entrypoint-initdb.d/009_safecustody.sql
COPY migrations/010_trustguard_rls_checkpoints.sql /docker-entrypoint-initdb.d/010_trustguard_rls_checkpoints.sql
COPY migrations/011_rag_audit.sql /docker-entrypoint-initdb.d/011_rag_audit.sql
COPY migrations/012_advanced_qr_kiosk.sql /docker-entrypoint-initdb.d/012_advanced_qr_kiosk.sql
COPY migrations/013_postgres_seed_and_pilot_tables.sql /docker-entrypoint-initdb.d/013_postgres_seed_and_pilot_tables.sql
COPY migrations/014_security_hardening.sql /docker-entrypoint-initdb.d/014_security_hardening.sql
COPY migrations/015_india_wide_platform.sql /docker-entrypoint-initdb.d/015_india_wide_platform.sql
COPY migrations/016_matchmind_rag_evidence.sql /docker-entrypoint-initdb.d/016_matchmind_rag_evidence.sql
