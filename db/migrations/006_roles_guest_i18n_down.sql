-- Rollback for FindIt Step 2 Migration (006_roles_guest_i18n.sql)

DROP TABLE IF EXISTS guest_found_reports;
DROP TABLE IF EXISTS password_reset_tokens;

UPDATE venues SET venue_type = 'other' WHERE venue_type IN ('hospital', 'airport');
ALTER TABLE venues DROP CONSTRAINT IF EXISTS venues_venue_type_check;
ALTER TABLE venues ADD CONSTRAINT venues_venue_type_check
    CHECK (venue_type IN (
        'railway_metro', 'bus_terminal', 'mall', 'college', 'restaurant',
        'hotel', 'office', 'event_organiser', 'other'
    ));

ALTER TABLE users DROP CONSTRAINT IF EXISTS users_preferred_language_check;
ALTER TABLE users DROP COLUMN IF EXISTS preferred_language;

UPDATE users SET role = 'user' WHERE role = 'police';
ALTER TABLE users DROP CONSTRAINT IF EXISTS users_role_check;
ALTER TABLE users ADD CONSTRAINT users_role_check
    CHECK (role IN ('user', 'venue', 'moderator', 'admin'));
