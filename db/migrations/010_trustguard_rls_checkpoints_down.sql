-- Rollback for FindIt Step 7 Migration (010_trustguard_rls_checkpoints.sql)

DROP POLICY IF EXISTS custody_records_owner_or_privileged ON custody_records;
DROP POLICY IF EXISTS audit_logs_admin_read ON audit_logs;
DROP POLICY IF EXISTS audit_logs_append_only_insert ON audit_logs;

ALTER TABLE custody_records DISABLE ROW LEVEL SECURITY;
ALTER TABLE chat_messages DISABLE ROW LEVEL SECURITY;
ALTER TABLE private_proofs DISABLE ROW LEVEL SECURITY;
ALTER TABLE audit_logs DISABLE ROW LEVEL SECURITY;

DROP TABLE IF EXISTS audit_checkpoints;
