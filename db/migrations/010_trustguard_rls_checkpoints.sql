-- FindIt Step 7 Migration: TrustGuard PostgreSQL RLS & Ed25519 Audit Checkpoints
-- Migration: 010_trustguard_rls_checkpoints.sql
-- Reversible via 010_trustguard_rls_checkpoints_down.sql.

-- 1. Signed audit checkpoints (Ed25519 signature over head hash + entry count)
CREATE TABLE IF NOT EXISTS audit_checkpoints (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    checkpoint_seq INTEGER NOT NULL UNIQUE,
    last_entry_hash TEXT NOT NULL,
    entry_count INTEGER NOT NULL,
    signature_hex TEXT NOT NULL,
    public_key_pem TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Enable PostgreSQL Row-Level Security (RLS) on sensitive tables.
-- Note: Application role bypasses only when explicitly configured as table owner
-- or when session setting `app.current_user_role = 'admin'` is set per transaction.
ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE private_proofs ENABLE ROW LEVEL SECURITY;
ALTER TABLE chat_messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE custody_records ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS audit_logs_append_only_insert ON audit_logs;
CREATE POLICY audit_logs_append_only_insert ON audit_logs
    FOR INSERT WITH CHECK (TRUE);

DROP POLICY IF EXISTS audit_logs_admin_read ON audit_logs;
CREATE POLICY audit_logs_admin_read ON audit_logs
    FOR SELECT USING (
        current_setting('app.current_user_role', TRUE) IN ('admin', 'moderator')
    );

DROP POLICY IF EXISTS custody_records_owner_or_privileged ON custody_records;
CREATE POLICY custody_records_owner_or_privileged ON custody_records
    FOR SELECT USING (
        declared_by_user_id::text = current_setting('app.current_user_id', TRUE)
        OR current_setting('app.current_user_role', TRUE) IN ('admin', 'police', 'venue', 'moderator')
    );
