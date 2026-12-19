"""Database connection abstraction supporting PostgreSQL (PostGIS+pgvector) and SQLite.

All SQL statements use parameterized bindings exclusively (no string interpolation).
When running locally on SQLite without Docker/PostgreSQL, triggers enforce the
same append-only immutability on `audit_logs` and foreign keys are strictly enabled.
"""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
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
    role TEXT NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'moderator', 'admin')),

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

CREATE TABLE IF NOT EXISTS categories (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL DEFAULT '',
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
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
    manual_override_by TEXT REFERENCES users(id),
    manual_override_reason TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (lost_report_id, found_report_id)
);
CREATE INDEX IF NOT EXISTS idx_matches_status ON matches (status, score_total);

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
            self._seed_default_campus_metadata()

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

    def fetchone(self, sql: str, params: tuple[Any, ...] | list[Any] = ()) -> dict[str, Any] | None:
        adapted = self._adapt_sql(sql)
        with self.connection() as conn:
            cur = conn.cursor()
            cur.execute(adapted, tuple(params))
            row = cur.fetchone()
            return dict(row) if row is not None else None

    def fetchall(self, sql: str, params: tuple[Any, ...] | list[Any] = ()) -> list[dict[str, Any]]:
        adapted = self._adapt_sql(sql)
        with self.connection() as conn:
            cur = conn.cursor()
            cur.execute(adapted, tuple(params))
            return [dict(r) for r in cur.fetchall()]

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
