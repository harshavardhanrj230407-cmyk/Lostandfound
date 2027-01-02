-- Rollback for 015_india_wide_platform.sql

DROP TABLE IF EXISTS notification_deliveries;
DROP TABLE IF EXISTS claim_proof_uploads;
DROP TABLE IF EXISTS custody_transfers;
DROP TABLE IF EXISTS police_delivery_attempts;
DROP TABLE IF EXISTS auth_login_events;
DROP TABLE IF EXISTS user_sessions;

ALTER TABLE custody_records DROP COLUMN IF EXISTS collection_centre_id;
ALTER TABLE custody_records DROP COLUMN IF EXISTS receipt_object_key;

ALTER TABLE police_routings DROP COLUMN IF EXISTS district;
ALTER TABLE police_routings DROP COLUMN IF EXISTS state;
ALTER TABLE police_routings DROP COLUMN IF EXISTS next_retry_at;
ALTER TABLE police_routings DROP COLUMN IF EXISTS idempotency_key;
ALTER TABLE police_routings DROP COLUMN IF EXISTS routing_stage;

ALTER TABLE police_jurisdictions DROP COLUMN IF EXISTS station_type;
ALTER TABLE police_jurisdictions DROP COLUMN IF EXISTS webhook_url;
ALTER TABLE police_jurisdictions DROP COLUMN IF EXISTS verified;
ALTER TABLE police_jurisdictions DROP COLUMN IF EXISTS district;

ALTER TABLE guest_found_reports DROP COLUMN IF EXISTS item_condition;
ALTER TABLE guest_found_reports DROP COLUMN IF EXISTS location_category;
ALTER TABLE guest_found_reports DROP COLUMN IF EXISTS city_town;
ALTER TABLE guest_found_reports DROP COLUMN IF EXISTS district;

ALTER TABLE found_reports DROP COLUMN IF EXISTS withdraw_reason;
ALTER TABLE found_reports DROP COLUMN IF EXISTS withdrawn_at;
ALTER TABLE found_reports DROP COLUMN IF EXISTS item_condition;
ALTER TABLE found_reports DROP COLUMN IF EXISTS location_category;
ALTER TABLE found_reports DROP COLUMN IF EXISTS city_town;
ALTER TABLE found_reports DROP COLUMN IF EXISTS district;
ALTER TABLE found_reports DROP COLUMN IF EXISTS state;
ALTER TABLE found_reports DROP COLUMN IF EXISTS reference_code;

ALTER TABLE lost_reports DROP COLUMN IF EXISTS withdraw_reason;
ALTER TABLE lost_reports DROP COLUMN IF EXISTS withdrawn_at;
ALTER TABLE lost_reports DROP COLUMN IF EXISTS location_category;
ALTER TABLE lost_reports DROP COLUMN IF EXISTS city_town;
ALTER TABLE lost_reports DROP COLUMN IF EXISTS district;
ALTER TABLE lost_reports DROP COLUMN IF EXISTS state;
ALTER TABLE lost_reports DROP COLUMN IF EXISTS reference_code;

ALTER TABLE users DROP COLUMN IF EXISTS assigned_station_id;
ALTER TABLE users DROP COLUMN IF EXISTS assigned_district;
ALTER TABLE users DROP COLUMN IF EXISTS assigned_state;
ALTER TABLE users DROP COLUMN IF EXISTS deactivated_at;
ALTER TABLE users DROP COLUMN IF EXISTS is_active;

ALTER TABLE users DROP CONSTRAINT IF EXISTS users_role_check;
ALTER TABLE users ADD CONSTRAINT users_role_check
    CHECK (role IN ('user', 'venue', 'police', 'moderator', 'admin'));
