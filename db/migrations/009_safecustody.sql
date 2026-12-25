-- FindIt Step 6 Migration: SafeCustody Deposit & Chain-of-Custody Records
-- Migration: 009_safecustody.sql
-- Reversible via 009_safecustody_down.sql.

CREATE TABLE IF NOT EXISTS custody_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    custody_ref TEXT NOT NULL UNIQUE,
    found_report_id UUID NOT NULL REFERENCES found_reports(id) ON DELETE CASCADE,
    declared_by_user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    centre_name TEXT NOT NULL,
    centre_type TEXT NOT NULL CHECK (centre_type IN ('police_station', 'verified_venue', 'transit_station', 'mall', 'collection_centre')),
    locality TEXT NOT NULL,
    receipt_ref TEXT,
    status TEXT NOT NULL DEFAULT 'declared' CHECK (status IN ('declared', 'acknowledged', 'handed_over', 'rejected')),
    officially_confirmed BOOLEAN NOT NULL DEFAULT FALSE,
    confirmed_by_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    confirmed_at TIMESTAMPTZ,
    notes TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_custody_found_report ON custody_records (found_report_id);
CREATE INDEX IF NOT EXISTS idx_custody_status ON custody_records (status, created_at);

CREATE TABLE IF NOT EXISTS custody_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    custody_id UUID NOT NULL REFERENCES custody_records(id) ON DELETE CASCADE,
    from_status TEXT,
    to_status TEXT NOT NULL,
    actor_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    actor_role TEXT NOT NULL,
    event_type TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_custody_events_cid ON custody_events (custody_id, created_at);
