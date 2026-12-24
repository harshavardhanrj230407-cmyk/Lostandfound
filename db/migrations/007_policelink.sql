-- FindIt Step 3 Migration: PoliceLink Mandatory Police-Routing System
-- Migration: 007_policelink.sql
-- Reversible via 007_policelink_down.sql.

CREATE TABLE IF NOT EXISTS police_jurisdictions (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    station_code TEXT NOT NULL UNIQUE,
    city TEXT NOT NULL DEFAULT 'Bengaluru',
    state TEXT NOT NULL DEFAULT 'Karnataka',
    country TEXT NOT NULL DEFAULT 'India',
    locality_id TEXT REFERENCES localities(id) ON DELETE SET NULL,
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    radius_km DOUBLE PRECISION NOT NULL DEFAULT 10.0,
    contact_email TEXT NOT NULL,
    api_mode TEXT NOT NULL DEFAULT 'manual_fallback' CHECK (api_mode IN ('manual_fallback', 'webhook_api')),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_police_juris_city ON police_jurisdictions (city, is_active);

CREATE TABLE IF NOT EXISTS police_officers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    jurisdiction_id TEXT NOT NULL REFERENCES police_jurisdictions(id) ON DELETE RESTRICT,
    badge_ref TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_police_officers_juris ON police_officers (jurisdiction_id, is_active);

CREATE TABLE IF NOT EXISTS police_routings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    lost_report_id UUID NOT NULL UNIQUE REFERENCES lost_reports(id) ON DELETE CASCADE,
    jurisdiction_id TEXT NOT NULL REFERENCES police_jurisdictions(id) ON DELETE RESTRICT,
    routing_ref TEXT NOT NULL UNIQUE,
    transmission_mode TEXT NOT NULL DEFAULT 'manual_fallback' CHECK (transmission_mode IN ('manual_fallback', 'webhook_api')),
    status TEXT NOT NULL DEFAULT 'pending_manual_submission' CHECK (status IN (
        'queued', 'pending_manual_submission', 'transmitted', 'delivery_failed',
        'acknowledged', 'under_review', 'info_required', 'closed'
    )),
    delivery_attempts INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    acknowledged_by UUID REFERENCES users(id) ON DELETE SET NULL,
    acknowledged_at TIMESTAMPTZ,
    official_case_ref TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_police_routings_juris ON police_routings (jurisdiction_id, status);
CREATE INDEX IF NOT EXISTS idx_police_routings_status ON police_routings (status, created_at);

CREATE TABLE IF NOT EXISTS police_routing_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    routing_id UUID NOT NULL REFERENCES police_routings(id) ON DELETE CASCADE,
    from_status TEXT,
    to_status TEXT NOT NULL,
    actor_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    actor_role TEXT NOT NULL,
    event_type TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_police_events_routing ON police_routing_events (routing_id, created_at);
