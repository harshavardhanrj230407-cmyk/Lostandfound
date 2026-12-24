-- FindIt Step 2 Migration: Police Role, Hospital/Airport Venue Types,
-- Password Reset Tokens, Guest Found Reports, and Language Preferences.
-- Migration: 006_roles_guest_i18n.sql
-- Reversible via 006_roles_guest_i18n_down.sql.

-- 1. Expand users.role CHECK constraint to include 'police'
ALTER TABLE users DROP CONSTRAINT IF EXISTS users_role_check;
ALTER TABLE users ADD CONSTRAINT users_role_check
    CHECK (role IN ('user', 'venue', 'police', 'moderator', 'admin'));

-- 2. Add preferred_language column for English, Kannada, Hindi i18n
ALTER TABLE users ADD COLUMN IF NOT EXISTS preferred_language TEXT NOT NULL DEFAULT 'en';
ALTER TABLE users DROP CONSTRAINT IF EXISTS users_preferred_language_check;
ALTER TABLE users ADD CONSTRAINT users_preferred_language_check
    CHECK (preferred_language IN ('en', 'kn', 'hi'));

-- 3. Expand venues.venue_type CHECK constraint to include 'hospital' and 'airport'
ALTER TABLE venues DROP CONSTRAINT IF EXISTS venues_venue_type_check;
ALTER TABLE venues ADD CONSTRAINT venues_venue_type_check
    CHECK (venue_type IN (
        'railway_metro', 'bus_terminal', 'mall', 'hospital', 'airport',
        'college', 'restaurant', 'hotel', 'office', 'event_organiser', 'other'
    ));

-- 4. Password reset tokens (hashed only; single-use, short TTL)
CREATE TABLE IF NOT EXISTS password_reset_tokens (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE,
    expires_at TIMESTAMPTZ NOT NULL,
    consumed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_pwd_reset_user ON password_reset_tokens (user_id, created_at);

-- 5. Guest Found Reports with encrypted contact details & OTP verification (Rule 2: strictly private)
CREATE TABLE IF NOT EXISTS guest_found_reports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    reference_code TEXT NOT NULL UNIQUE,
    category TEXT NOT NULL CHECK (category IN ('phone', 'wallet', 'keys', 'bag', 'documents', 'jewelry', 'pets', 'other')),
    description TEXT NOT NULL,
    color TEXT,
    brand TEXT,
    distinguishing_marks TEXT,
    found_at TIMESTAMPTZ NOT NULL,
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    approx_area_name TEXT NOT NULL,
    landmark TEXT,
    city TEXT NOT NULL DEFAULT 'Bengaluru',
    state TEXT NOT NULL DEFAULT 'Karnataka',
    country TEXT NOT NULL DEFAULT 'India',
    held_at_type TEXT NOT NULL CHECK (held_at_type IN ('finder', 'police_station', 'security_desk', 'dropoff_partner')),
    held_at_details_ciphertext BYTEA,
    held_at_details_iv BYTEA,
    held_at_details_tag BYTEA,
    contact_email_ciphertext BYTEA NOT NULL,
    contact_email_iv BYTEA NOT NULL,
    contact_email_tag BYTEA NOT NULL,
    contact_email_hmac TEXT NOT NULL,
    contact_phone_ciphertext BYTEA,
    contact_phone_iv BYTEA,
    contact_phone_tag BYTEA,
    contact_otp_hash TEXT NOT NULL,
    contact_otp_attempts INTEGER NOT NULL DEFAULT 0,
    contact_otp_expires_at TIMESTAMPTZ NOT NULL,
    contact_verified_at TIMESTAMPTZ,
    status TEXT NOT NULL DEFAULT 'pending_verification' CHECK (status IN (
        'pending_verification', 'submitted', 'under_review', 'closed'
    )),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_guest_found_status ON guest_found_reports (status, category);
CREATE INDEX IF NOT EXISTS idx_guest_found_email_hmac ON guest_found_reports (contact_email_hmac);
