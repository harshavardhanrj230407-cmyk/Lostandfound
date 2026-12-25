-- FindIt Step 11 Migration: Smart QR / Kiosk Recovery Stations
-- Migration: 012_advanced_qr_kiosk.sql
-- Reversible via 012_advanced_qr_kiosk_down.sql.

CREATE TABLE IF NOT EXISTS recovery_stations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    station_code TEXT NOT NULL UNIQUE,
    label TEXT NOT NULL,
    station_type TEXT NOT NULL CHECK (station_type IN ('qr_desk', 'esp32_kiosk', 'nfc_point')),
    locality TEXT NOT NULL,
    city TEXT NOT NULL DEFAULT 'Bengaluru',
    venue_id UUID REFERENCES venues(id) ON DELETE SET NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_recovery_stations_city ON recovery_stations (city, is_active);
