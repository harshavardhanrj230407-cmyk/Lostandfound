-- FindIt Blocker Fix Migration: Pilot/Survey Tables & Demo Police Jurisdictions
-- Migration: 013_postgres_seed_and_pilot_tables.sql
-- Reversible via 013_postgres_seed_and_pilot_tables_down.sql.

CREATE TABLE IF NOT EXISTS pilot_feedback (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    category TEXT NOT NULL DEFAULT 'general',
    comment TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS anonymous_survey_responses (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    age_band TEXT NOT NULL,
    primary_role TEXT NOT NULL,
    city TEXT NOT NULL,
    lost_item_recently TEXT NOT NULL,
    would_use_findit TEXT NOT NULL,
    trust_strangers INTEGER NOT NULL CHECK (trust_strangers BETWEEN 1 AND 5),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Seed demo Bengaluru police jurisdictions (idempotent, @example.test placeholders only)
INSERT INTO police_jurisdictions (
    id, name, station_code, city, state, country, locality_id,
    latitude, longitude, radius_km, contact_email, api_mode, is_active
) VALUES
    ('blr-jayanagar-ps', 'Jayanagar Demo Police Desk', 'BLR-DEMO-JAY', 'Bengaluru', 'Karnataka', 'India', 'blr-jayanagar', 12.9250, 77.5938, 8.0, 'jayanagar.ps@example.test', 'manual_fallback', TRUE),
    ('blr-koramangala-ps', 'Koramangala Demo Police Desk', 'BLR-DEMO-KOR', 'Bengaluru', 'Karnataka', 'India', 'blr-koramangala', 12.9352, 77.6245, 8.0, 'koramangala.ps@example.test', 'manual_fallback', TRUE),
    ('blr-indiranagar-ps', 'Indiranagar Demo Police Desk', 'BLR-DEMO-IND', 'Bengaluru', 'Karnataka', 'India', 'blr-indiranagar', 12.9784, 77.6408, 10.0, 'indiranagar.ps@example.test', 'manual_fallback', TRUE),
    ('blr-central-ps', 'Bengaluru Central Demo Police Desk', 'BLR-DEMO-CEN', 'Bengaluru', 'Karnataka', 'India', 'blr-majestic', 12.9767, 77.5713, 25.0, 'central.ps@example.test', 'manual_fallback', TRUE)
ON CONFLICT (id) DO NOTHING;
