"""Database connection abstraction supporting PostgreSQL (PostGIS+pgvector) and SQLite.

All SQL statements use parameterized bindings exclusively (no string interpolation).
When running locally on SQLite without Docker/PostgreSQL, triggers enforce the
same append-only immutability on `audit_logs` and foreign keys are strictly enabled.
"""

from __future__ import annotations

import sqlite3
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SQLITE_SCHEMA = """
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    email_verified INTEGER NOT NULL DEFAULT 0,
    password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'venue', 'police', 'custody_officer', 'moderator', 'admin', 'superadmin')),
    preferred_language TEXT NOT NULL DEFAULT 'en' CHECK (preferred_language IN ('en', 'kn', 'hi')),
    is_active INTEGER NOT NULL DEFAULT 1,
    deactivated_at TEXT,
    assigned_state TEXT,
    assigned_district TEXT,
    assigned_station_id TEXT,

    phone_ciphertext BLOB,
    phone_iv BLOB,
    phone_tag BLOB,
    phone_key_version INTEGER NOT NULL DEFAULT 1,
    phone_hmac TEXT,
    phone_verified INTEGER NOT NULL DEFAULT 0,

    address_ciphertext BLOB,
    address_iv BLOB,
    address_tag BLOB,
    address_key_version INTEGER NOT NULL DEFAULT 1,

    totp_secret_ciphertext BLOB,
    totp_secret_iv BLOB,
    totp_secret_tag BLOB,
    totp_enabled INTEGER NOT NULL DEFAULT 0,

    failed_login_attempts INTEGER NOT NULL DEFAULT 0,
    locked_until TEXT,
    trust_score REAL NOT NULL DEFAULT 5.0,
    rating_count INTEGER NOT NULL DEFAULT 0,

    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'suspended', 'deleted')),
    dpdp_consent_at TEXT,
    marketing_consent INTEGER NOT NULL DEFAULT 0,
    deleted_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_users_email ON users (email);
CREATE INDEX IF NOT EXISTS idx_users_status ON users (status);
CREATE INDEX IF NOT EXISTS idx_users_phone_hmac ON users (phone_hmac);

CREATE TABLE IF NOT EXISTS refresh_tokens (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_family_id TEXT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    expires_at TEXT NOT NULL,
    revoked_at TEXT,
    replaced_by_id TEXT REFERENCES refresh_tokens(id),
    user_agent TEXT,
    ip_address TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_refresh_user ON refresh_tokens (user_id);
CREATE INDEX IF NOT EXISTS idx_refresh_family ON refresh_tokens (token_family_id);

CREATE TABLE IF NOT EXISTS revoked_access_tokens (
    jti TEXT PRIMARY KEY,
    expires_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_revoked_access_expires ON revoked_access_tokens (expires_at);

CREATE TABLE IF NOT EXISTS otp_challenges (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    channel TEXT NOT NULL CHECK (channel IN ('email', 'phone')),
    code_hash TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    expires_at TEXT NOT NULL,
    consumed_at TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_otp_user ON otp_challenges (user_id, channel, created_at);

CREATE TABLE IF NOT EXISTS password_reset_tokens (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE,
    expires_at TEXT NOT NULL,
    consumed_at TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_pwd_reset_user ON password_reset_tokens (user_id, created_at);

CREATE TABLE IF NOT EXISTS user_sessions (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    jti TEXT NOT NULL UNIQUE,
    refresh_token_id TEXT,
    ip_address TEXT,
    user_agent TEXT,
    device_label TEXT,
    created_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    revoked_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_user_sessions_user ON user_sessions (user_id, created_at);

CREATE TABLE IF NOT EXISTS auth_login_events (
    id TEXT PRIMARY KEY,
    user_id TEXT REFERENCES users(id) ON DELETE CASCADE,
    email_hmac TEXT,
    success INTEGER NOT NULL,
    failure_reason TEXT,
    ip_address TEXT,
    user_agent TEXT,
    suspicious INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_auth_login_events_user ON auth_login_events (user_id, created_at);

CREATE TABLE IF NOT EXISTS guest_found_reports (
    id TEXT PRIMARY KEY,
    reference_code TEXT NOT NULL UNIQUE,
    category TEXT NOT NULL CHECK (category IN ('phone', 'wallet', 'keys', 'bag', 'documents', 'jewelry', 'pets', 'other')),
    description TEXT NOT NULL,
    color TEXT,
    brand TEXT,
    distinguishing_marks TEXT,
    found_at TEXT NOT NULL,
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    approx_area_name TEXT NOT NULL,
    landmark TEXT,
    district TEXT,
    city TEXT NOT NULL DEFAULT 'Bengaluru',
    city_town TEXT,
    state TEXT NOT NULL DEFAULT 'Karnataka',
    country TEXT NOT NULL DEFAULT 'India',
    location_category TEXT NOT NULL DEFAULT 'other',
    item_condition TEXT NOT NULL DEFAULT 'unknown',
    held_at_type TEXT NOT NULL CHECK (held_at_type IN ('finder', 'police_station', 'security_desk', 'dropoff_partner')),
    held_at_details_ciphertext BLOB,
    held_at_details_iv BLOB,
    held_at_details_tag BLOB,
    contact_email_ciphertext BLOB NOT NULL,
    contact_email_iv BLOB NOT NULL,
    contact_email_tag BLOB NOT NULL,
    contact_email_hmac TEXT NOT NULL,
    contact_phone_ciphertext BLOB,
    contact_phone_iv BLOB,
    contact_phone_tag BLOB,
    contact_otp_hash TEXT NOT NULL,
    contact_otp_attempts INTEGER NOT NULL DEFAULT 0,
    contact_otp_expires_at TEXT NOT NULL,
    contact_verified_at TEXT,
    status TEXT NOT NULL DEFAULT 'pending_verification' CHECK (status IN (
        'pending_verification', 'submitted', 'under_review', 'closed'
    )),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_guest_found_status ON guest_found_reports (status, category);
CREATE INDEX IF NOT EXISTS idx_guest_found_email_hmac ON guest_found_reports (contact_email_hmac);

CREATE TABLE IF NOT EXISTS categories (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL DEFAULT '',
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS regions (
    id TEXT PRIMARY KEY,
    country TEXT NOT NULL,
    state TEXT NOT NULL,
    city TEXT NOT NULL,
    center_lat REAL NOT NULL,
    center_lng REAL NOT NULL,
    default_radius_km REAL NOT NULL DEFAULT 10.0,
    is_active INTEGER NOT NULL DEFAULT 1,
    is_default INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS localities (
    id TEXT PRIMARY KEY,
    region_id TEXT REFERENCES regions(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    locality_type TEXT NOT NULL DEFAULT 'locality',
    landmark_hint TEXT NOT NULL DEFAULT '',
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (region_id, name)
);
CREATE INDEX IF NOT EXISTS idx_localities_region ON localities (region_id, is_active);

CREATE TABLE IF NOT EXISTS venues (
    id TEXT PRIMARY KEY,
    owner_user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    legal_name TEXT NOT NULL,
    venue_type TEXT NOT NULL CHECK (venue_type IN (
        'railway_metro', 'bus_terminal', 'mall', 'hospital', 'airport',
        'college', 'restaurant', 'hotel', 'office', 'event_organiser', 'other'
    )),
    address TEXT NOT NULL,
    country TEXT NOT NULL DEFAULT 'India',
    state TEXT NOT NULL DEFAULT 'Karnataka',
    city TEXT NOT NULL DEFAULT 'Bengaluru',
    locality_id TEXT REFERENCES localities(id) ON DELETE SET NULL,
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    official_email TEXT NOT NULL,
    official_phone TEXT,
    website TEXT,
    registration_ref TEXT,
    doc_storage_key TEXT,
    hours TEXT NOT NULL DEFAULT '',
    handover_instructions TEXT NOT NULL DEFAULT '',
    verification_status TEXT NOT NULL DEFAULT 'submitted' CHECK (verification_status IN (
        'submitted', 'under_review', 'verified', 'rejected', 'suspended'
    )),
    duplicate_flag INTEGER NOT NULL DEFAULT 0,
    flag_reasons TEXT NOT NULL DEFAULT '',
    verified_by TEXT REFERENCES users(id) ON DELETE SET NULL,
    verified_at TEXT,
    verification_note TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_venues_status ON venues (verification_status, city);
CREATE INDEX IF NOT EXISTS idx_venues_owner ON venues (owner_user_id);

CREATE TABLE IF NOT EXISTS venue_staff (
    id TEXT PRIMARY KEY,
    venue_id TEXT NOT NULL REFERENCES venues(id) ON DELETE CASCADE,
    user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
    invited_email TEXT NOT NULL,
    staff_role TEXT NOT NULL CHECK (staff_role IN ('manager', 'front_desk')),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('invited', 'active', 'removed')),
    invited_by TEXT REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_venue_staff_venue ON venue_staff (venue_id, status);

CREATE TABLE IF NOT EXISTS venue_verification_history (
    id TEXT PRIMARY KEY,
    venue_id TEXT NOT NULL REFERENCES venues(id) ON DELETE CASCADE,
    from_status TEXT,
    to_status TEXT NOT NULL,
    actor_user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
    actor_role TEXT NOT NULL,
    checklist_json TEXT NOT NULL DEFAULT '{}',
    reason TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_venue_hist_venue ON venue_verification_history (venue_id, created_at);

CREATE TABLE IF NOT EXISTS venue_inventory (
    id TEXT PRIMARY KEY,
    venue_id TEXT NOT NULL REFERENCES venues(id) ON DELETE CASCADE,
    found_report_id TEXT REFERENCES found_reports(id) ON DELETE SET NULL,
    item_summary TEXT NOT NULL,
    category TEXT NOT NULL,
    storage_location TEXT NOT NULL,
    received_by_name TEXT NOT NULL,
    received_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'in_custody' CHECK (status IN ('in_custody', 'claim_pending', 'handed_over', 'disposed')),
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_venue_inv_venue ON venue_inventory (venue_id, status);

CREATE TABLE IF NOT EXISTS pilot_feedback (
    id TEXT PRIMARY KEY,
    user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    category TEXT NOT NULL DEFAULT 'general',
    comment TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS anonymous_survey_responses (
    id TEXT PRIMARY KEY,
    age_band TEXT NOT NULL,
    primary_role TEXT NOT NULL,
    city TEXT NOT NULL,
    lost_item_recently TEXT NOT NULL,
    would_use_findit TEXT NOT NULL,
    trust_strangers INTEGER NOT NULL CHECK (trust_strangers BETWEEN 1 AND 5),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS notification_preferences (
    user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    email_match_leads INTEGER NOT NULL DEFAULT 1,
    email_claims INTEGER NOT NULL DEFAULT 1,
    email_handover INTEGER NOT NULL DEFAULT 1,
    web_push_enabled INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS campus_locations (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    area_type TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    latitude REAL NOT NULL DEFAULT 12.9052,
    longitude REAL NOT NULL DEFAULT 77.5621,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS report_status_history (
    id TEXT PRIMARY KEY,
    report_type TEXT NOT NULL CHECK (report_type IN ('lost', 'found')),
    report_id TEXT NOT NULL,
    from_status TEXT,
    to_status TEXT NOT NULL,
    actor_user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
    actor_role TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_status_history_report ON report_status_history (report_type, report_id, created_at);

CREATE TABLE IF NOT EXISTS lost_reports (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    category TEXT NOT NULL CHECK (category IN ('phone', 'wallet', 'keys', 'bag', 'documents', 'jewelry', 'pets', 'other')),
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    brand TEXT,
    color TEXT,
    size TEXT,
    distinguishing_marks TEXT,
    lost_at TEXT NOT NULL,
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    search_radius_km REAL NOT NULL DEFAULT 10.0,
    approx_area_name TEXT NOT NULL,
    reference_code TEXT,
    state TEXT NOT NULL DEFAULT 'Karnataka',
    district TEXT,
    city_town TEXT,
    location_category TEXT NOT NULL DEFAULT 'other',
    withdrawn_at TEXT,
    withdraw_reason TEXT,
    exact_address_ciphertext BLOB,
    exact_address_iv BLOB,
    exact_address_tag BLOB,
    reward_amount REAL,
    reward_currency TEXT NOT NULL DEFAULT 'INR',
    contact_preference TEXT NOT NULL DEFAULT 'in_app_only' CHECK (contact_preference IN ('in_app_only', 'opt_in_after_verify')),
    campus_location_id TEXT REFERENCES campus_locations(id) ON DELETE SET NULL,
    review_note TEXT,
    reviewed_by TEXT REFERENCES users(id) ON DELETE SET NULL,
    reviewed_at TEXT,
    status TEXT NOT NULL DEFAULT 'pending_review' CHECK (status IN (
        'pending_review', 'open', 'potential_match', 'verification_pending', 'verified',
        'handover_scheduled', 'returned_closed', 'rejected', 'expired', 'disputed'
    )),
    text_embedding TEXT,
    image_embedding TEXT,
    merged_into_id TEXT REFERENCES lost_reports(id),
    retention_expires_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    closed_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_lost_status_cat ON lost_reports (status, category);
CREATE INDEX IF NOT EXISTS idx_lost_user ON lost_reports (user_id, created_at);
CREATE INDEX IF NOT EXISTS idx_lost_geo ON lost_reports (latitude, longitude);

CREATE TABLE IF NOT EXISTS found_reports (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    category TEXT NOT NULL CHECK (category IN ('phone', 'wallet', 'keys', 'bag', 'documents', 'jewelry', 'pets', 'other')),
    public_summary TEXT NOT NULL,
    description TEXT NOT NULL,
    color TEXT,
    brand TEXT,
    distinguishing_marks TEXT,
    found_at TEXT NOT NULL,
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    approx_area_name TEXT NOT NULL,
    reference_code TEXT,
    state TEXT NOT NULL DEFAULT 'Karnataka',
    district TEXT,
    city_town TEXT,
    location_category TEXT NOT NULL DEFAULT 'other',
    item_condition TEXT NOT NULL DEFAULT 'unknown',
    withdrawn_at TEXT,
    withdraw_reason TEXT,
    held_at_type TEXT NOT NULL CHECK (held_at_type IN ('finder', 'police_station', 'security_desk', 'dropoff_partner')),
    held_at_details_ciphertext BLOB,
    held_at_details_iv BLOB,
    held_at_details_tag BLOB,
    inspection_notes_ciphertext BLOB,
    inspection_notes_iv BLOB,
    inspection_notes_tag BLOB,
    campus_location_id TEXT REFERENCES campus_locations(id) ON DELETE SET NULL,
    review_note TEXT,
    reviewed_by TEXT REFERENCES users(id) ON DELETE SET NULL,
    reviewed_at TEXT,
    status TEXT NOT NULL DEFAULT 'pending_review' CHECK (status IN (
        'pending_review', 'open', 'potential_match', 'verification_pending', 'verified',
        'handover_scheduled', 'returned_closed', 'rejected', 'expired', 'disputed'
    )),
    text_embedding TEXT,
    image_embedding TEXT,
    merged_into_id TEXT REFERENCES found_reports(id),
    retention_expires_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    closed_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_found_status_cat ON found_reports (status, category);
CREATE INDEX IF NOT EXISTS idx_found_user ON found_reports (user_id, created_at);
CREATE INDEX IF NOT EXISTS idx_found_geo ON found_reports (latitude, longitude);

CREATE TABLE IF NOT EXISTS report_images (
    id TEXT PRIMARY KEY,
    report_type TEXT NOT NULL CHECK (report_type IN ('lost', 'found')),
    lost_report_id TEXT REFERENCES lost_reports(id) ON DELETE CASCADE,
    found_report_id TEXT REFERENCES found_reports(id) ON DELETE CASCADE,
    uploader_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    storage_key TEXT NOT NULL UNIQUE,
    mime_type TEXT NOT NULL CHECK (mime_type IN ('image/jpeg', 'image/png', 'image/webp')),
    byte_size INTEGER NOT NULL,
    sha256_hex TEXT NOT NULL,
    exif_stripped INTEGER NOT NULL DEFAULT 1,
    document_masked INTEGER NOT NULL DEFAULT 0,
    moderation_status TEXT NOT NULL DEFAULT 'approved' CHECK (moderation_status IN ('approved', 'flagged', 'rejected')),
    malware_scan_status TEXT NOT NULL DEFAULT 'clean' CHECK (malware_scan_status IN ('clean', 'infected', 'skipped_unavailable')),
    image_embedding TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_img_lost ON report_images (lost_report_id);
CREATE INDEX IF NOT EXISTS idx_img_found ON report_images (found_report_id);

CREATE TABLE IF NOT EXISTS private_proofs (
    id TEXT PRIMARY KEY,
    lost_report_id TEXT NOT NULL UNIQUE REFERENCES lost_reports(id) ON DELETE CASCADE,
    ciphertext BLOB NOT NULL,
    iv BLOB NOT NULL,
    auth_tag BLOB NOT NULL,
    wrapped_dek BLOB NOT NULL,
    key_version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS matches (
    id TEXT PRIMARY KEY,
    lost_report_id TEXT NOT NULL REFERENCES lost_reports(id) ON DELETE CASCADE,
    found_report_id TEXT NOT NULL REFERENCES found_reports(id) ON DELETE CASCADE,
    score_total REAL NOT NULL,
    score_text REAL NOT NULL,
    score_image REAL NOT NULL,
    score_location REAL NOT NULL,
    score_time REAL NOT NULL,
    score_attributes REAL NOT NULL,
    distance_km REAL NOT NULL,
    explanation TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'notified' CHECK (status IN (
        'pending', 'notified', 'claiming', 'verified', 'rejected', 'manual_confirmed', 'manual_rejected'
    )),
    model_version TEXT NOT NULL DEFAULT 'matchmind-v1',
    decision_state TEXT NOT NULL DEFAULT 'possible_candidate',
    embedding_model_id TEXT NOT NULL DEFAULT 'deterministic-384d',
    llm_provider TEXT NOT NULL DEFAULT 'none',
    prompt_version TEXT NOT NULL DEFAULT 'rag-compare-v1',
    retrieval_config_json TEXT NOT NULL DEFAULT '{}',
    scoring_config_json TEXT NOT NULL DEFAULT '{}',
    validation_passed INTEGER NOT NULL DEFAULT 1,
    validation_errors_json TEXT NOT NULL DEFAULT '[]',
    is_provisional_score INTEGER NOT NULL DEFAULT 1,
    manual_override_by TEXT REFERENCES users(id),
    manual_override_reason TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (lost_report_id, found_report_id)
);
CREATE INDEX IF NOT EXISTS idx_matches_status ON matches (status, score_total);

CREATE TABLE IF NOT EXISTS match_evidence_records (
    id TEXT PRIMARY KEY,
    match_id TEXT REFERENCES matches(id) ON DELETE CASCADE,
    lost_report_id TEXT NOT NULL REFERENCES lost_reports(id) ON DELETE CASCADE,
    found_report_id TEXT NOT NULL REFERENCES found_reports(id) ON DELETE CASCADE,
    evidence_context_json TEXT NOT NULL DEFAULT '{}',
    attribute_comparisons_json TEXT NOT NULL DEFAULT '[]',
    contradictions_json TEXT NOT NULL DEFAULT '[]',
    multimodal_analysis_json TEXT NOT NULL DEFAULT '{}',
    validation_result_json TEXT NOT NULL DEFAULT '{}',
    engine_version TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_match_evidence_pair ON match_evidence_records (lost_report_id, found_report_id, created_at);

CREATE TABLE IF NOT EXISTS match_human_reviews (
    id TEXT PRIMARY KEY,
    match_id TEXT NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
    reviewer_user_id TEXT NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    reviewer_role TEXT NOT NULL,
    trigger_reason TEXT NOT NULL,
    decision TEXT NOT NULL CHECK (decision IN ('confirmed', 'dismissed', 'wrong', 'needs_info')),
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_match_human_reviews_match ON match_human_reviews (match_id, created_at);

CREATE TABLE IF NOT EXISTS claims (
    id TEXT PRIMARY KEY,
    match_id TEXT NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
    lost_report_id TEXT NOT NULL REFERENCES lost_reports(id) ON DELETE CASCADE,
    found_report_id TEXT NOT NULL REFERENCES found_reports(id) ON DELETE CASCADE,
    claimant_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    finder_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    status TEXT NOT NULL DEFAULT 'pending_verification' CHECK (status IN (
        'pending_verification', 'locked_out', 'passed_awaiting_finder', 'passed_awaiting_admin',
        'admin_declined', 'verified', 'handover_scheduled', 'returned_closed', 'rejected', 'disputed'
    )),
    admin_decision_reason TEXT,
    admin_decided_by TEXT REFERENCES users(id) ON DELETE SET NULL,
    admin_decided_at TEXT,
    handover_recorded_by TEXT REFERENCES users(id) ON DELETE SET NULL,
    questions_ciphertext BLOB NOT NULL,
    questions_iv BLOB NOT NULL,
    questions_tag BLOB NOT NULL,
    questions_wrapped_dek BLOB NOT NULL,
    attempt_count INTEGER NOT NULL DEFAULT 0,
    locked_until TEXT,
    finder_confirmed_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (match_id, claimant_id)
);
CREATE INDEX IF NOT EXISTS idx_claims_status ON claims (status);
CREATE INDEX IF NOT EXISTS idx_claims_claimant ON claims (claimant_id);
CREATE INDEX IF NOT EXISTS idx_claims_finder ON claims (finder_id);

CREATE TABLE IF NOT EXISTS verification_attempts (
    id TEXT PRIMARY KEY,
    claim_id TEXT NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
    attempt_number INTEGER NOT NULL,
    answers_ciphertext BLOB NOT NULL,
    answers_iv BLOB NOT NULL,
    answers_tag BLOB NOT NULL,
    score REAL NOT NULL,
    passed INTEGER NOT NULL,
    evaluation_summary TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_verif_claim ON verification_attempts (claim_id, attempt_number);

CREATE TABLE IF NOT EXISTS chat_threads (
    id TEXT PRIMARY KEY,
    claim_id TEXT NOT NULL UNIQUE REFERENCES claims(id) ON DELETE CASCADE,
    owner_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    finder_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    owner_contact_opt_in INTEGER NOT NULL DEFAULT 0,
    finder_contact_opt_in INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'closed', 'locked', 'purged')),
    retention_expires_at TEXT,
    created_at TEXT NOT NULL,
    closed_at TEXT
);

CREATE TABLE IF NOT EXISTS chat_messages (
    id TEXT PRIMARY KEY,
    thread_id TEXT NOT NULL REFERENCES chat_threads(id) ON DELETE CASCADE,
    sender_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    ciphertext BLOB NOT NULL,
    iv BLOB NOT NULL,
    auth_tag BLOB NOT NULL,
    wrapped_dek BLOB NOT NULL,
    key_version INTEGER NOT NULL DEFAULT 1,
    moderation_flagged INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_chat_msg_thread ON chat_messages (thread_id, created_at);

CREATE TABLE IF NOT EXISTS handover_codes (
    id TEXT PRIMARY KEY,
    claim_id TEXT NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
    issued_to_user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    code_hash TEXT NOT NULL,
    recommended_spot TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    used_at TEXT,
    used_by_user_id TEXT REFERENCES users(id),
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_handover_claim ON handover_codes (claim_id, created_at);

CREATE TABLE IF NOT EXISTS ratings (
    id TEXT PRIMARY KEY,
    claim_id TEXT NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
    rater_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    ratee_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    score INTEGER NOT NULL CHECK (score BETWEEN 1 AND 5),
    comment TEXT,
    created_at TEXT NOT NULL,
    UNIQUE (claim_id, rater_id)
);

CREATE TABLE IF NOT EXISTS flags (
    id TEXT PRIMARY KEY,
    target_type TEXT NOT NULL CHECK (target_type IN ('lost_report', 'found_report', 'claim', 'user', 'chat_message', 'image')),
    target_id TEXT NOT NULL,
    reporter_id TEXT REFERENCES users(id) ON DELETE SET NULL,
    reason TEXT NOT NULL,
    severity TEXT NOT NULL DEFAULT 'medium' CHECK (severity IN ('low', 'medium', 'high', 'critical')),
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'reviewing', 'resolved_action', 'dismissed')),
    resolved_by TEXT REFERENCES users(id),
    resolution_note TEXT,
    created_at TEXT NOT NULL,
    resolved_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_flags_status ON flags (status, severity, created_at);

CREATE TABLE IF NOT EXISTS notifications (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    link_path TEXT,
    read_at TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_notif_user ON notifications (user_id, read_at, created_at);

CREATE TABLE IF NOT EXISTS matchmind_model_versions (
    id TEXT PRIMARY KEY,
    version TEXT NOT NULL UNIQUE,
    backend TEXT NOT NULL,
    weights_json TEXT NOT NULL DEFAULT '{}',
    metrics_json TEXT NOT NULL DEFAULT '{}',
    dataset_size INTEGER NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS matchmind_feedback (
    id TEXT PRIMARY KEY,
    match_id TEXT NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
    actor_user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
    outcome TEXT NOT NULL CHECK (outcome IN ('confirmed', 'dismissed', 'wrong')),
    features_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_mm_feedback_match ON matchmind_feedback (match_id, created_at);

CREATE TABLE IF NOT EXISTS police_jurisdictions (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    station_code TEXT NOT NULL UNIQUE,
    city TEXT NOT NULL DEFAULT 'Bengaluru',
    district TEXT,
    state TEXT NOT NULL DEFAULT 'Karnataka',
    country TEXT NOT NULL DEFAULT 'India',
    locality_id TEXT REFERENCES localities(id) ON DELETE SET NULL,
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    radius_km REAL NOT NULL DEFAULT 10.0,
    contact_email TEXT NOT NULL,
    api_mode TEXT NOT NULL DEFAULT 'manual_fallback' CHECK (api_mode IN ('manual_fallback', 'webhook_api')),
    webhook_url TEXT,
    station_type TEXT NOT NULL DEFAULT 'police_station',
    verified INTEGER NOT NULL DEFAULT 1,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_police_juris_city ON police_jurisdictions (city, is_active);

CREATE TABLE IF NOT EXISTS police_officers (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    jurisdiction_id TEXT NOT NULL REFERENCES police_jurisdictions(id) ON DELETE RESTRICT,
    badge_ref TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_police_officers_juris ON police_officers (jurisdiction_id, is_active);

CREATE TABLE IF NOT EXISTS police_routings (
    id TEXT PRIMARY KEY,
    lost_report_id TEXT NOT NULL UNIQUE REFERENCES lost_reports(id) ON DELETE CASCADE,
    jurisdiction_id TEXT REFERENCES police_jurisdictions(id) ON DELETE RESTRICT,
    routing_ref TEXT NOT NULL UNIQUE,
    transmission_mode TEXT NOT NULL DEFAULT 'manual_fallback' CHECK (transmission_mode IN ('manual_fallback', 'webhook_api')),
    routing_stage TEXT NOT NULL DEFAULT 'internally_routed',
    status TEXT NOT NULL DEFAULT 'pending_manual_submission' CHECK (status IN (
        'queued', 'pending_manual_submission', 'transmitted', 'delivery_failed',
        'acknowledged', 'under_review', 'info_required', 'closed'
    )),
    delivery_attempts INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    idempotency_key TEXT,
    next_retry_at TEXT,
    state TEXT,
    district TEXT,
    acknowledged_by TEXT REFERENCES users(id) ON DELETE SET NULL,
    acknowledged_at TEXT,
    official_case_ref TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_police_routings_juris ON police_routings (jurisdiction_id, status);
CREATE INDEX IF NOT EXISTS idx_police_routings_status ON police_routings (status, created_at);

CREATE TABLE IF NOT EXISTS police_delivery_attempts (
    id TEXT PRIMARY KEY,
    routing_id TEXT NOT NULL REFERENCES police_routings(id) ON DELETE CASCADE,
    attempt_no INTEGER NOT NULL,
    idempotency_key TEXT NOT NULL,
    target_url TEXT,
    http_status INTEGER,
    response_excerpt TEXT,
    error_message TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_police_delivery_attempts_routing ON police_delivery_attempts (routing_id, attempt_no);

CREATE TABLE IF NOT EXISTS police_routing_events (
    id TEXT PRIMARY KEY,
    routing_id TEXT NOT NULL REFERENCES police_routings(id) ON DELETE CASCADE,
    from_status TEXT,
    to_status TEXT NOT NULL,
    actor_user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
    actor_role TEXT NOT NULL,
    event_type TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_police_events_routing ON police_routing_events (routing_id, created_at);

CREATE TABLE IF NOT EXISTS custody_records (
    id TEXT PRIMARY KEY,
    custody_ref TEXT NOT NULL UNIQUE,
    found_report_id TEXT NOT NULL REFERENCES found_reports(id) ON DELETE CASCADE,
    declared_by_user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    venue_id TEXT REFERENCES venues(id) ON DELETE SET NULL,
    centre_name TEXT NOT NULL,
    centre_type TEXT NOT NULL CHECK (centre_type IN ('police_station', 'verified_venue', 'transit_station', 'mall', 'collection_centre')),
    locality TEXT NOT NULL,
    receipt_ref TEXT,
    receipt_object_key TEXT,
    collection_centre_id TEXT,
    status TEXT NOT NULL DEFAULT 'declared' CHECK (status IN ('declared', 'acknowledged', 'handed_over', 'rejected')),
    officially_confirmed INTEGER NOT NULL DEFAULT 0,
    confirmed_by_user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
    confirmed_at TEXT,
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_custody_found_report ON custody_records (found_report_id);
CREATE INDEX IF NOT EXISTS idx_custody_status ON custody_records (status, created_at);

CREATE TABLE IF NOT EXISTS custody_events (
    id TEXT PRIMARY KEY,
    custody_id TEXT NOT NULL REFERENCES custody_records(id) ON DELETE CASCADE,
    from_status TEXT,
    to_status TEXT NOT NULL,
    actor_user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
    actor_role TEXT NOT NULL,
    event_type TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_custody_events_cid ON custody_events (custody_id, created_at);

CREATE TABLE IF NOT EXISTS custody_transfers (
    id TEXT PRIMARY KEY,
    custody_id TEXT NOT NULL REFERENCES custody_records(id) ON DELETE CASCADE,
    from_centre_id TEXT,
    to_centre_id TEXT NOT NULL,
    initiated_by TEXT REFERENCES users(id) ON DELETE SET NULL,
    acknowledged_by TEXT REFERENCES users(id) ON DELETE SET NULL,
    transfer_note TEXT,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'acknowledged', 'cancelled')),
    created_at TEXT NOT NULL,
    acknowledged_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_custody_transfers_custody ON custody_transfers (custody_id, created_at);

CREATE TABLE IF NOT EXISTS claim_proof_uploads (
    id TEXT PRIMARY KEY,
    claim_id TEXT NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
    uploaded_by TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    object_key TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    scan_status TEXT NOT NULL DEFAULT 'clean',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_claim_proofs_claim ON claim_proof_uploads (claim_id);

CREATE TABLE IF NOT EXISTS notification_deliveries (
    id TEXT PRIMARY KEY,
    notification_id TEXT REFERENCES notifications(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    channel TEXT NOT NULL CHECK (channel IN ('in_app', 'email', 'sms')),
    template_key TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'sent', 'failed', 'skipped')),
    attempts INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    idempotency_key TEXT,
    sent_at TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_notif_deliveries_user ON notification_deliveries (user_id, created_at);

CREATE TABLE IF NOT EXISTS audit_checkpoints (
    id TEXT PRIMARY KEY,
    checkpoint_seq INTEGER NOT NULL UNIQUE,
    last_entry_hash TEXT NOT NULL,
    entry_count INTEGER NOT NULL,
    signature_hex TEXT NOT NULL,
    public_key_pem TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS rag_retrieval_logs (
    id TEXT PRIMARY KEY,
    actor_user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
    actor_role TEXT NOT NULL,
    redacted_query TEXT NOT NULL,
    retrieved_doc_ids TEXT NOT NULL DEFAULT '',
    injection_blocked INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_rag_logs_created ON rag_retrieval_logs (created_at);

CREATE TABLE IF NOT EXISTS recovery_stations (
    id TEXT PRIMARY KEY,
    station_code TEXT NOT NULL UNIQUE,
    label TEXT NOT NULL,
    station_type TEXT NOT NULL CHECK (station_type IN ('qr_desk', 'esp32_kiosk', 'nfc_point')),
    locality TEXT NOT NULL,
    city TEXT NOT NULL DEFAULT 'Bengaluru',
    venue_id TEXT REFERENCES venues(id) ON DELETE SET NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_recovery_stations_city ON recovery_stations (city, is_active);

CREATE TABLE IF NOT EXISTS audit_logs (
    id TEXT PRIMARY KEY,
    actor_user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
    actor_role TEXT NOT NULL,
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id TEXT NOT NULL,
    ip_address TEXT,
    user_agent TEXT,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    prev_hash TEXT NOT NULL,
    entry_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_logs (created_at);
CREATE INDEX IF NOT EXISTS idx_audit_action ON audit_logs (action);

CREATE TRIGGER IF NOT EXISTS trg_audit_no_update
BEFORE UPDATE ON audit_logs
BEGIN
    SELECT RAISE(ABORT, 'audit_logs is append-only; UPDATE prohibited');
END;

CREATE TRIGGER IF NOT EXISTS trg_audit_no_delete
BEFORE DELETE ON audit_logs
BEGIN
    SELECT RAISE(ABORT, 'audit_logs is append-only; DELETE prohibited');
END;
"""


class Database:
    """Thread-safe parameterized DB wrapper supporting SQLite (dev/test) and PostgreSQL (prod)."""

    def __init__(self, database_url: str) -> None:
        self.database_url = database_url
        self.is_postgres = database_url.startswith("postgresql")
        self._lock = threading.RLock()
        self._sqlite_conn: sqlite3.Connection | None = None
        self._pg_pool = None

        if self.is_postgres:
            import psycopg  # type: ignore
            from psycopg.rows import dict_row  # type: ignore

            self._psycopg = psycopg
            self._dict_row = dict_row
        else:
            db_path = database_url.replace("sqlite:///", "", 1)
            if db_path != ":memory:":
                Path(db_path).parent.mkdir(parents=True, exist_ok=True)
            self._sqlite_conn = sqlite3.connect(db_path, check_same_thread=False)
            self._sqlite_conn.row_factory = sqlite3.Row
            self._sqlite_conn.executescript(SQLITE_SCHEMA)
            self._sqlite_conn.commit()
            self._apply_sqlite_public_platform_columns()
            self._apply_sqlite_m2_columns()
            self._apply_sqlite_security_columns()
            self._apply_sqlite_india_wide_columns()
            self._seed_default_campus_metadata()
            self._seed_public_platform_metadata()
            self._seed_demo_police_jurisdictions()

    def _apply_sqlite_security_columns(self) -> None:
        """Idempotently add security hardening columns to existing SQLite databases."""
        existing_custody = {
            row["name"] for row in self.fetchall("PRAGMA table_info(custody_records)")
        }
        if "venue_id" not in existing_custody:
            self.execute("ALTER TABLE custody_records ADD COLUMN venue_id TEXT")

    def _apply_sqlite_india_wide_columns(self) -> None:
        """Idempotently add India-wide platform columns to existing SQLite databases."""
        add_cols = {
            "users": [
                ("is_active", "INTEGER NOT NULL DEFAULT 1"),
                ("deactivated_at", "TEXT"),
                ("assigned_state", "TEXT"),
                ("assigned_district", "TEXT"),
                ("assigned_station_id", "TEXT"),
            ],
            "lost_reports": [
                ("reference_code", "TEXT"),
                ("district", "TEXT"),
                ("city_town", "TEXT"),
                ("location_category", "TEXT NOT NULL DEFAULT 'other'"),
                ("withdrawn_at", "TEXT"),
                ("withdraw_reason", "TEXT"),
            ],
            "found_reports": [
                ("reference_code", "TEXT"),
                ("district", "TEXT"),
                ("city_town", "TEXT"),
                ("location_category", "TEXT NOT NULL DEFAULT 'other'"),
                ("item_condition", "TEXT NOT NULL DEFAULT 'unknown'"),
                ("withdrawn_at", "TEXT"),
                ("withdraw_reason", "TEXT"),
            ],
            "guest_found_reports": [
                ("district", "TEXT"),
                ("city_town", "TEXT"),
                ("location_category", "TEXT NOT NULL DEFAULT 'other'"),
                ("item_condition", "TEXT NOT NULL DEFAULT 'unknown'"),
            ],
            "police_jurisdictions": [
                ("district", "TEXT"),
                ("verified", "INTEGER NOT NULL DEFAULT 1"),
                ("webhook_url", "TEXT"),
                ("station_type", "TEXT NOT NULL DEFAULT 'police_station'"),
            ],
            "police_routings": [
                ("routing_stage", "TEXT NOT NULL DEFAULT 'internally_routed'"),
                ("idempotency_key", "TEXT"),
                ("next_retry_at", "TEXT"),
                ("state", "TEXT"),
                ("district", "TEXT"),
            ],
            "custody_records": [
                ("receipt_object_key", "TEXT"),
                ("collection_centre_id", "TEXT"),
            ],
            "matches": [
                ("decision_state", "TEXT NOT NULL DEFAULT 'possible_candidate'"),
                ("embedding_model_id", "TEXT NOT NULL DEFAULT 'deterministic-384d'"),
                ("llm_provider", "TEXT NOT NULL DEFAULT 'none'"),
                ("prompt_version", "TEXT NOT NULL DEFAULT 'rag-compare-v1'"),
                ("retrieval_config_json", "TEXT NOT NULL DEFAULT '{}'"),
                ("scoring_config_json", "TEXT NOT NULL DEFAULT '{}'"),
                ("validation_passed", "INTEGER NOT NULL DEFAULT 1"),
                ("validation_errors_json", "TEXT NOT NULL DEFAULT '[]'"),
                ("is_provisional_score", "INTEGER NOT NULL DEFAULT 1"),
            ],
        }
        for table, cols in add_cols.items():
            existing = {
                row["name"]
                for row in self.fetchall(f"PRAGMA table_info({table})")  # nosec B608 - fixed literal table dict.
            }
            for col_name, col_def in cols:
                if col_name not in existing:
                    self.execute(
                        f"ALTER TABLE {table} ADD COLUMN {col_name} {col_def}"  # nosec B608 - fixed literal defs.
                    )

    def _seed_demo_police_jurisdictions(self) -> None:
        """Seed demo/placeholder Bengaluru police jurisdictions (no real personal data)."""
        from datetime import UTC, datetime

        now_iso = datetime.now(UTC).isoformat()
        stations = [
            (
                "blr-jayanagar-ps",
                "Jayanagar Demo Police Desk",
                "BLR-DEMO-JAY",
                "blr-jayanagar",
                12.9250,
                77.5938,
                8.0,
                "jayanagar.ps@example.test",
            ),
            (
                "blr-koramangala-ps",
                "Koramangala Demo Police Desk",
                "BLR-DEMO-KOR",
                "blr-koramangala",
                12.9352,
                77.6245,
                8.0,
                "koramangala.ps@example.test",
            ),
            (
                "blr-indiranagar-ps",
                "Indiranagar Demo Police Desk",
                "BLR-DEMO-IND",
                "blr-indiranagar",
                12.9784,
                77.6408,
                10.0,
                "indiranagar.ps@example.test",
            ),
            (
                "blr-central-ps",
                "Bengaluru Central Demo Police Desk",
                "BLR-DEMO-CEN",
                "blr-majestic",
                12.9767,
                77.5713,
                25.0,
                "central.ps@example.test",
            ),
        ]
        for jid, name, code, loc_id, lat, lng, radius, email in stations:
            self.execute(
                """
                INSERT OR IGNORE INTO police_jurisdictions (
                    id, name, station_code, city, state, country, locality_id,
                    latitude, longitude, radius_km, contact_email, api_mode, is_active,
                    created_at, updated_at
                ) VALUES (?, ?, ?, 'Bengaluru', 'Karnataka', 'India', ?, ?, ?, ?, ?, 'manual_fallback', 1, ?, ?)
                """,
                (jid, name, code, loc_id, lat, lng, radius, email, now_iso, now_iso),
            )

    def _apply_sqlite_m2_columns(self) -> None:
        """Idempotently add Step 2 columns to existing SQLite databases."""
        existing_users = {row["name"] for row in self.fetchall("PRAGMA table_info(users)")}
        if "preferred_language" not in existing_users:
            self.execute(
                "ALTER TABLE users ADD COLUMN preferred_language TEXT NOT NULL DEFAULT 'en'"
            )

    def _apply_sqlite_public_platform_columns(self) -> None:
        """Idempotently add Phase 1 city/locality/landmark/venue columns to existing SQLite DBs."""
        new_cols = (
            ("country", "TEXT NOT NULL DEFAULT 'India'"),
            ("state", "TEXT NOT NULL DEFAULT 'Karnataka'"),
            ("city", "TEXT NOT NULL DEFAULT 'Bengaluru'"),
            ("locality_id", "TEXT"),
            ("landmark", "TEXT"),
            ("venue_id", "TEXT"),
        )
        for table in ("lost_reports", "found_reports"):
            existing = {
                row["name"]
                for row in self.fetchall(f"PRAGMA table_info({table})")  # nosec B608 - fixed literal table list.
            }
            for col_name, col_def in new_cols:
                if col_name not in existing:
                    self.execute(
                        f"ALTER TABLE {table} ADD COLUMN {col_name} {col_def}"  # nosec B608 - fixed literal definitions.
                    )
        match_cols = (
            ("strength_label", "TEXT NOT NULL DEFAULT 'Possible'"),
            ("review_state", "TEXT NOT NULL DEFAULT 'pending'"),
            ("reviewed_by", "TEXT"),
            ("reviewed_at", "TEXT"),
            ("review_note", "TEXT"),
        )
        existing_match = {row["name"] for row in self.fetchall("PRAGMA table_info(matches)")}
        for col_name, col_def in match_cols:
            if col_name not in existing_match:
                self.execute(
                    f"ALTER TABLE matches ADD COLUMN {col_name} {col_def}"  # nosec B608 - fixed literal definitions.
                )
        if "model_version" not in existing_match:
            self.execute(
                "ALTER TABLE matches ADD COLUMN model_version TEXT NOT NULL DEFAULT 'matchmind-v1'"
            )

    def _seed_public_platform_metadata(self) -> None:
        """Seed Bengaluru launch region and editable localities (no personal data)."""
        from datetime import UTC, datetime

        now_iso = datetime.now(UTC).isoformat()
        self.execute(
            """
            INSERT OR IGNORE INTO regions (
                id, country, state, city, center_lat, center_lng, default_radius_km,
                is_active, is_default, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, 1, ?, ?)
            """,
            (
                "bengaluru",
                "India",
                "Karnataka",
                "Bengaluru",
                12.9716,
                77.5946,
                10.0,
                now_iso,
                now_iso,
            ),
        )
        bengaluru_localities = [
            (
                "blr-jayanagar",
                "Jayanagar",
                "locality",
                "Jayanagar 4th Block Complex / Metro",
                12.9250,
                77.5938,
            ),
            (
                "blr-koramangala",
                "Koramangala",
                "locality",
                "Forum / Sony World Signal",
                12.9352,
                77.6245,
            ),
            (
                "blr-indiranagar",
                "Indiranagar",
                "locality",
                "100 Feet Road / Indiranagar Metro",
                12.9784,
                77.6408,
            ),
            (
                "blr-majestic",
                "Majestic",
                "transit_hub",
                "KSR Bengaluru Railway / Kempegowda Bus Stand",
                12.9767,
                77.5713,
            ),
            (
                "blr-mg-road",
                "MG Road",
                "commercial",
                "MG Road Metro / Church Street",
                12.9756,
                77.6066,
            ),
            (
                "blr-whitefield",
                "Whitefield",
                "locality",
                "ITPL / Phoenix Marketcity",
                12.9698,
                77.7499,
            ),
            (
                "blr-hsr-layout",
                "HSR Layout",
                "locality",
                "BDA Complex / Agara Lake",
                12.9121,
                77.6446,
            ),
            (
                "blr-malleshwaram",
                "Malleshwaram",
                "locality",
                "Orion Mall / 8th Cross",
                13.0031,
                77.5643,
            ),
            (
                "blr-electronic-city",
                "Electronic City",
                "locality",
                "Phase 1 Toll Gate / Tech Parks",
                12.8399,
                77.6770,
            ),
            (
                "blr-hebbal",
                "Hebbal",
                "transit_hub",
                "Hebbal Flyover / Esteem Mall",
                13.0358,
                77.5970,
            ),
        ]
        for lid, name, ltype, hint, lat, lon in bengaluru_localities:
            self.execute(
                """
                INSERT OR IGNORE INTO localities (
                    id, region_id, name, locality_type, landmark_hint, latitude, longitude,
                    is_active, created_at, updated_at
                ) VALUES (?, 'bengaluru', ?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (lid, name, ltype, hint, lat, lon, now_iso, now_iso),
            )

    def _seed_default_campus_metadata(self) -> None:
        """Seed default categories and KSIT campus areas (no personal data)."""
        from datetime import UTC, datetime

        now_iso = datetime.now(UTC).isoformat()
        default_categories = [
            ("phone", "Phone & Electronics", "Mobile phones, laptops, chargers, earphones"),
            ("wallet", "Wallet & Cards", "Wallets, purses, ATM/metro cards"),
            ("keys", "Keys", "Room, locker, bike, and car keys"),
            ("bag", "Bag & Backpack", "Backpacks, laptop bags, pouches"),
            ("documents", "Documents & ID", "Student ID cards, notebooks, certificates"),
            ("jewelry", "Jewelry & Watches", "Watches, rings, bracelets, spectacles"),
            ("pets", "Pets", "Lost or found pets near campus"),
            ("other", "Other", "Bottles, umbrellas, stationery, and misc items"),
        ]
        for cid, name, desc in default_categories:
            self.execute(
                """
                INSERT OR IGNORE INTO categories (id, name, description, is_active, created_at, updated_at)
                VALUES (?, ?, ?, 1, ?, ?)
                """,
                (cid, name, desc, now_iso, now_iso),
            )
        default_locations = [
            (
                "ksit-classrooms",
                "Classrooms",
                "classrooms",
                "KSIT academic lecture halls and classrooms",
                12.9052,
                77.5621,
            ),
            (
                "ksit-laboratories",
                "Laboratories",
                "laboratories",
                "Computer, electronics, and science labs",
                12.9054,
                77.5623,
            ),
            (
                "ksit-library",
                "Library",
                "library",
                "KSIT central library and reading room",
                12.9050,
                77.5619,
            ),
            (
                "ksit-corridors",
                "Corridors",
                "corridors",
                "Main building corridors and staircases",
                12.9053,
                77.5622,
            ),
            (
                "ksit-canteen",
                "Canteen",
                "canteen",
                "Campus canteen and food court area",
                12.9049,
                77.5625,
            ),
            (
                "ksit-sports-ground",
                "Sports Ground",
                "sports_ground",
                "Outdoor playground and sports area",
                12.9047,
                77.5617,
            ),
            (
                "ksit-security-desk",
                "Security Desk",
                "security_desk",
                "Main gate security office and lost-and-found desk",
                12.9056,
                77.5620,
            ),
        ]
        for lid, name, area_type, desc, lat, lon in default_locations:
            self.execute(
                """
                INSERT OR IGNORE INTO campus_locations (
                    id, name, area_type, description, latitude, longitude, is_active, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (lid, name, area_type, desc, lat, lon, now_iso, now_iso),
            )

    def _adapt_sql(self, sql: str) -> str:
        if not self.is_postgres:
            return sql
        # Convert SQLite '?' parameter placeholders to psycopg '%s'
        return sql.replace("?", "%s")

    @contextmanager
    def connection(self) -> Iterator[Any]:
        if self.is_postgres:
            with self._psycopg.connect(self.database_url, row_factory=self._dict_row) as conn:
                yield conn
        else:
            if self._sqlite_conn is None:
                raise RuntimeError("SQLite connection is not initialized.")
            with self._lock:
                yield self._sqlite_conn

    def execute(self, sql: str, params: tuple[Any, ...] | list[Any] = ()) -> int:
        adapted = self._adapt_sql(sql)
        with self.connection() as conn:
            cur = conn.cursor()
            cur.execute(adapted, tuple(params))
            conn.commit()
            return cur.rowcount

    @contextmanager
    def transaction(
        self,
        *,
        rls_user_id: str | None = None,
        rls_role: str | None = None,
    ) -> Iterator[Any]:
        """Execute multiple statements atomically, rolling back on any error.

        On PostgreSQL, also sets transaction-local RLS session variables
        (`app.current_user_id`, `app.current_user_role`) via `set_config(..., true)`.
        """
        if self.is_postgres:
            with self._psycopg.connect(self.database_url, row_factory=self._dict_row) as conn:
                try:
                    if rls_user_id is not None or rls_role is not None:
                        with conn.cursor() as cur:
                            cur.execute(
                                "SELECT set_config('app.current_user_id', %s, true), "
                                "set_config('app.current_user_role', %s, true)",
                                (rls_user_id or "", rls_role or ""),
                            )
                    yield _TxCursor(conn, self._adapt_sql, self._normalize_pg_row, is_pg=True)
                    conn.commit()
                except Exception:
                    conn.rollback()
                    raise
        else:
            if self._sqlite_conn is None:
                raise RuntimeError("SQLite connection is not initialized.")
            with self._lock:
                try:
                    self._sqlite_conn.execute("BEGIN")
                    yield _TxCursor(self._sqlite_conn, self._adapt_sql, lambda r: r, is_pg=False)
                    self._sqlite_conn.commit()
                except Exception:
                    self._sqlite_conn.rollback()
                    raise

    def _normalize_pg_row(self, row: dict[str, Any]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for k, v in row.items():
            if isinstance(v, uuid.UUID):
                out[k] = str(v)
            elif isinstance(v, datetime):
                out[k] = (
                    v.replace(tzinfo=UTC) if v.tzinfo is None else v.astimezone(UTC)
                ).isoformat()
            elif isinstance(v, memoryview):
                out[k] = bytes(v)
            else:
                out[k] = v
        return out

    def fetchone(self, sql: str, params: tuple[Any, ...] | list[Any] = ()) -> dict[str, Any] | None:
        adapted = self._adapt_sql(sql)
        with self.connection() as conn:
            cur = conn.cursor()
            cur.execute(adapted, tuple(params))
            row = cur.fetchone()
            if row is None:
                return None
            d = dict(row)
            return self._normalize_pg_row(d) if self.is_postgres else d

    def fetchall(self, sql: str, params: tuple[Any, ...] | list[Any] = ()) -> list[dict[str, Any]]:
        adapted = self._adapt_sql(sql)
        with self.connection() as conn:
            cur = conn.cursor()
            cur.execute(adapted, tuple(params))
            rows = [dict(r) for r in cur.fetchall()]
            return [self._normalize_pg_row(r) for r in rows] if self.is_postgres else rows

    def check_connection(self) -> None:
        if self.is_postgres:
            try:
                self.fetchone("SELECT 1 AS ready")
            except self._psycopg.Error as exc:
                raise DatabaseUnavailable("PostgreSQL connection failed.") from exc
        else:
            try:
                self.fetchone("SELECT 1 AS ready")
            except sqlite3.Error as exc:
                raise DatabaseUnavailable("SQLite connection failed.") from exc

    def close(self) -> None:
        if self._sqlite_conn is not None:
            with self._lock:
                self._sqlite_conn.close()
                self._sqlite_conn = None


class DatabaseUnavailable(RuntimeError):
    """Raised when the configured database cannot answer a health check."""


class _TxCursor:
    """Transactional query helper bound to an open DB transaction."""

    def __init__(self, conn: Any, adapt_fn: Any, normalize_fn: Any, *, is_pg: bool) -> None:
        self._conn = conn
        self._adapt = adapt_fn
        self._normalize = normalize_fn
        self._is_pg = is_pg

    def execute(self, sql: str, params: tuple[Any, ...] | list[Any] = ()) -> int:
        cur = self._conn.cursor()
        cur.execute(self._adapt(sql), tuple(params))
        return cur.rowcount

    def fetchone(self, sql: str, params: tuple[Any, ...] | list[Any] = ()) -> dict[str, Any] | None:
        cur = self._conn.cursor()
        cur.execute(self._adapt(sql), tuple(params))
        row = cur.fetchone()
        if row is None:
            return None
        d = dict(row)
        return self._normalize(d) if self._is_pg else d
