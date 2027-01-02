-- FindIt India-Wide Single-Phase Migration
-- Migration: 015_india_wide_platform.sql
-- Reversible via 015_india_wide_platform_down.sql.

-- 1. Roles, account lifecycle, and jurisdiction assignment on users
ALTER TABLE users DROP CONSTRAINT IF EXISTS users_role_check;
ALTER TABLE users ADD CONSTRAINT users_role_check
    CHECK (role IN ('user', 'venue', 'police', 'custody_officer', 'moderator', 'admin', 'superadmin'));

ALTER TABLE users ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE users ADD COLUMN IF NOT EXISTS deactivated_at TIMESTAMPTZ;
ALTER TABLE users ADD COLUMN IF NOT EXISTS assigned_state TEXT;
ALTER TABLE users ADD COLUMN IF NOT EXISTS assigned_district TEXT;
ALTER TABLE users ADD COLUMN IF NOT EXISTS assigned_station_id TEXT;

-- 2. User sessions & login audit history
CREATE TABLE IF NOT EXISTS user_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    jti TEXT NOT NULL UNIQUE,
    refresh_token_id UUID,
    ip_address TEXT,
    user_agent TEXT,
    device_label TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    revoked_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_user_sessions_user ON user_sessions (user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS auth_login_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id) ON DELETE CASCADE,
    email_hmac TEXT,
    success BOOLEAN NOT NULL,
    failure_reason TEXT,
    ip_address TEXT,
    user_agent TEXT,
    suspicious BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_auth_login_events_user ON auth_login_events (user_id, created_at DESC);

-- 3. India-wide hierarchy & lifecycle columns on lost_reports, found_reports, guest_found_reports
ALTER TABLE lost_reports ADD COLUMN IF NOT EXISTS reference_code TEXT;
ALTER TABLE lost_reports ADD COLUMN IF NOT EXISTS state TEXT NOT NULL DEFAULT 'Karnataka';
ALTER TABLE lost_reports ADD COLUMN IF NOT EXISTS district TEXT;
ALTER TABLE lost_reports ADD COLUMN IF NOT EXISTS city_town TEXT;
ALTER TABLE lost_reports ADD COLUMN IF NOT EXISTS location_category TEXT NOT NULL DEFAULT 'other';
ALTER TABLE lost_reports ADD COLUMN IF NOT EXISTS withdrawn_at TIMESTAMPTZ;
ALTER TABLE lost_reports ADD COLUMN IF NOT EXISTS withdraw_reason TEXT;

UPDATE lost_reports SET city_town = COALESCE(city_town, city) WHERE city_town IS NULL;

ALTER TABLE found_reports ADD COLUMN IF NOT EXISTS reference_code TEXT;
ALTER TABLE found_reports ADD COLUMN IF NOT EXISTS state TEXT NOT NULL DEFAULT 'Karnataka';
ALTER TABLE found_reports ADD COLUMN IF NOT EXISTS district TEXT;
ALTER TABLE found_reports ADD COLUMN IF NOT EXISTS city_town TEXT;
ALTER TABLE found_reports ADD COLUMN IF NOT EXISTS location_category TEXT NOT NULL DEFAULT 'other';
ALTER TABLE found_reports ADD COLUMN IF NOT EXISTS item_condition TEXT NOT NULL DEFAULT 'unknown';
ALTER TABLE found_reports ADD COLUMN IF NOT EXISTS withdrawn_at TIMESTAMPTZ;
ALTER TABLE found_reports ADD COLUMN IF NOT EXISTS withdraw_reason TEXT;

UPDATE found_reports SET city_town = COALESCE(city_town, city) WHERE city_town IS NULL;

ALTER TABLE guest_found_reports ADD COLUMN IF NOT EXISTS district TEXT;
ALTER TABLE guest_found_reports ADD COLUMN IF NOT EXISTS city_town TEXT;
ALTER TABLE guest_found_reports ADD COLUMN IF NOT EXISTS location_category TEXT NOT NULL DEFAULT 'other';
ALTER TABLE guest_found_reports ADD COLUMN IF NOT EXISTS item_condition TEXT NOT NULL DEFAULT 'unknown';

-- 4. PoliceLink India-wide jurisdictions, nullable unserved routing, webhook delivery attempts
ALTER TABLE police_jurisdictions ADD COLUMN IF NOT EXISTS district TEXT;
ALTER TABLE police_jurisdictions ADD COLUMN IF NOT EXISTS verified BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE police_jurisdictions ADD COLUMN IF NOT EXISTS webhook_url TEXT;
ALTER TABLE police_jurisdictions ADD COLUMN IF NOT EXISTS station_type TEXT NOT NULL DEFAULT 'police_station';

ALTER TABLE police_routings ALTER COLUMN jurisdiction_id DROP NOT NULL;
ALTER TABLE police_routings ADD COLUMN IF NOT EXISTS routing_stage TEXT NOT NULL DEFAULT 'internally_routed';
ALTER TABLE police_routings ADD COLUMN IF NOT EXISTS idempotency_key TEXT;
ALTER TABLE police_routings ADD COLUMN IF NOT EXISTS next_retry_at TIMESTAMPTZ;
ALTER TABLE police_routings ADD COLUMN IF NOT EXISTS state TEXT;
ALTER TABLE police_routings ADD COLUMN IF NOT EXISTS district TEXT;

CREATE TABLE IF NOT EXISTS police_delivery_attempts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    routing_id UUID NOT NULL REFERENCES police_routings(id) ON DELETE CASCADE,
    attempt_no INTEGER NOT NULL,
    idempotency_key TEXT NOT NULL,
    target_url TEXT,
    http_status INTEGER,
    response_excerpt TEXT,
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_police_delivery_attempts_routing ON police_delivery_attempts (routing_id, attempt_no);

-- 5. SafeCustody receipts & transfers + claim proof uploads
ALTER TABLE custody_records ADD COLUMN IF NOT EXISTS receipt_object_key TEXT;
ALTER TABLE custody_records ADD COLUMN IF NOT EXISTS collection_centre_id TEXT;

CREATE TABLE IF NOT EXISTS custody_transfers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    custody_id UUID NOT NULL REFERENCES custody_records(id) ON DELETE CASCADE,
    from_centre_id TEXT,
    to_centre_id TEXT NOT NULL,
    initiated_by UUID REFERENCES users(id) ON DELETE SET NULL,
    acknowledged_by UUID REFERENCES users(id) ON DELETE SET NULL,
    transfer_note TEXT,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'acknowledged', 'cancelled')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    acknowledged_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_custody_transfers_custody ON custody_transfers (custody_id, created_at DESC);

CREATE TABLE IF NOT EXISTS claim_proof_uploads (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    claim_id UUID NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
    uploaded_by UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    object_key TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    scan_status TEXT NOT NULL DEFAULT 'clean',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_claim_proofs_claim ON claim_proof_uploads (claim_id);

-- 6. Notification delivery tracking
CREATE TABLE IF NOT EXISTS notification_deliveries (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    notification_id UUID REFERENCES notifications(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    channel TEXT NOT NULL CHECK (channel IN ('in_app', 'email', 'sms')),
    template_key TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'sent', 'failed', 'skipped')),
    attempts INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    idempotency_key TEXT,
    sent_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_notif_deliveries_user ON notification_deliveries (user_id, created_at DESC);

-- 7. Complete PostgreSQL RLS policies for non-owner application roles
DROP POLICY IF EXISTS private_proofs_owner_or_admin ON private_proofs;
CREATE POLICY private_proofs_owner_or_admin ON private_proofs
    FOR SELECT USING (
        current_setting('app.current_user_role', TRUE) IN ('admin', 'superadmin', 'moderator')
        OR EXISTS (
            SELECT 1 FROM lost_reports lr
            WHERE lr.id = private_proofs.lost_report_id
              AND lr.user_id::text = current_setting('app.current_user_id', TRUE)
        )
    );
DROP POLICY IF EXISTS private_proofs_owner_insert ON private_proofs;
CREATE POLICY private_proofs_owner_insert ON private_proofs
    FOR INSERT WITH CHECK (
        current_setting('app.current_user_role', TRUE) IN ('admin', 'superadmin', 'moderator')
        OR EXISTS (
            SELECT 1 FROM lost_reports lr
            WHERE lr.id = private_proofs.lost_report_id
              AND lr.user_id::text = current_setting('app.current_user_id', TRUE)
        )
    );

DROP POLICY IF EXISTS chat_messages_party_or_admin ON chat_messages;
CREATE POLICY chat_messages_party_or_admin ON chat_messages
    FOR SELECT USING (
        current_setting('app.current_user_role', TRUE) IN ('admin', 'superadmin', 'moderator')
        OR EXISTS (
            SELECT 1 FROM chat_threads ct
            WHERE ct.id = chat_messages.thread_id
              AND (
                  ct.owner_id::text = current_setting('app.current_user_id', TRUE)
                  OR ct.finder_id::text = current_setting('app.current_user_id', TRUE)
              )
        )
    );
DROP POLICY IF EXISTS chat_messages_party_insert ON chat_messages;
CREATE POLICY chat_messages_party_insert ON chat_messages
    FOR INSERT WITH CHECK (
        sender_id::text = current_setting('app.current_user_id', TRUE)
        OR current_setting('app.current_user_role', TRUE) IN ('admin', 'superadmin', 'moderator')
    );

DROP POLICY IF EXISTS custody_records_owner_or_privileged ON custody_records;
CREATE POLICY custody_records_owner_or_privileged ON custody_records
    FOR SELECT USING (
        declared_by_user_id::text = current_setting('app.current_user_id', TRUE)
        OR current_setting('app.current_user_role', TRUE) IN ('admin', 'superadmin', 'police', 'custody_officer', 'venue', 'moderator')
    );
DROP POLICY IF EXISTS custody_records_insert ON custody_records;
CREATE POLICY custody_records_insert ON custody_records
    FOR INSERT WITH CHECK (
        declared_by_user_id::text = current_setting('app.current_user_id', TRUE)
        OR current_setting('app.current_user_role', TRUE) IN ('admin', 'superadmin', 'police', 'custody_officer', 'venue', 'moderator')
    );
DROP POLICY IF EXISTS custody_records_update ON custody_records;
CREATE POLICY custody_records_update ON custody_records
    FOR UPDATE USING (
        declared_by_user_id::text = current_setting('app.current_user_id', TRUE)
        OR current_setting('app.current_user_role', TRUE) IN ('admin', 'superadmin', 'police', 'custody_officer', 'venue', 'moderator')
    );

DROP POLICY IF EXISTS audit_logs_admin_read ON audit_logs;
CREATE POLICY audit_logs_admin_read ON audit_logs
    FOR SELECT USING (
        current_setting('app.current_user_role', TRUE) IN ('admin', 'superadmin', 'moderator')
    );
