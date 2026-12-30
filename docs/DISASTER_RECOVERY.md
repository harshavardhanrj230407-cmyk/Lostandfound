# Disaster Recovery & Backups

## PostgreSQL Backups

- **Backup script**: `backend/scripts/backup_postgres.sh` (runs `pg_dump` with custom compressed format).
- **Restore verification**: `backend/scripts/restore_test_postgres.sh` (restores into a temporary test database and verifies table counts).

## Ed25519 Audit Checkpoints

- Set `FINDIT_TRUSTGUARD_SIGNING_KEY_PEM` in the host secret manager in production (never commit the private key).
- `POST /api/v1/admin/trustguard/checkpoints` returns an `external_anchor_bundle` containing `checkpoint_seq`, `last_entry_hash`, `entry_count`, `signature_hex`, and `public_key_pem`.
- Store/mirror `external_anchor_bundle` outside the primary database (e.g. immutable S3 object or append-only log bucket) so database-level tampering can be detected independently.
- Verify the full `audit_logs` hash chain via `AuditService.verify_chain()`.
