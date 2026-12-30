-- Rollback for 014_security_hardening.sql

DROP POLICY IF EXISTS chat_messages_party_or_admin ON chat_messages;
DROP POLICY IF EXISTS private_proofs_owner_or_admin ON private_proofs;
DROP INDEX IF EXISTS idx_custody_venue;
ALTER TABLE custody_records DROP COLUMN IF EXISTS venue_id;
