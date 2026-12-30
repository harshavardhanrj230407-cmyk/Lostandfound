-- FindIt Security Hardening Migration (Items 1 & 3)
-- Migration: 014_security_hardening.sql
-- Reversible via 014_security_hardening_down.sql.

-- 1. Bind custody records to a specific venue when deposited at a verified venue
ALTER TABLE custody_records
    ADD COLUMN IF NOT EXISTS venue_id UUID REFERENCES venues(id) ON DELETE SET NULL;
CREATE INDEX IF NOT EXISTS idx_custody_venue ON custody_records (venue_id, status);

-- 2. Complete PostgreSQL Row-Level Security policies on private_proofs & chat_messages
DROP POLICY IF EXISTS private_proofs_owner_or_admin ON private_proofs;
CREATE POLICY private_proofs_owner_or_admin ON private_proofs
    FOR SELECT USING (
        current_setting('app.current_user_role', TRUE) IN ('admin', 'moderator')
        OR EXISTS (
            SELECT 1 FROM lost_reports lr
            WHERE lr.id = private_proofs.lost_report_id
              AND lr.user_id::text = current_setting('app.current_user_id', TRUE)
        )
    );

DROP POLICY IF EXISTS chat_messages_party_or_admin ON chat_messages;
CREATE POLICY chat_messages_party_or_admin ON chat_messages
    FOR SELECT USING (
        current_setting('app.current_user_role', TRUE) IN ('admin', 'moderator')
        OR EXISTS (
            SELECT 1 FROM chat_threads ct
            WHERE ct.id = chat_messages.thread_id
              AND (
                  ct.owner_id::text = current_setting('app.current_user_id', TRUE)
                  OR ct.finder_id::text = current_setting('app.current_user_id', TRUE)
              )
        )
    );
