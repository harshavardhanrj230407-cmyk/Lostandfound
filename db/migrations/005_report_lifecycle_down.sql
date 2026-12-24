-- Rollback for 005_report_lifecycle.sql (PostgreSQL 16)

ALTER TABLE lost_reports DROP CONSTRAINT IF EXISTS lost_reports_status_check;
ALTER TABLE lost_reports ADD CONSTRAINT lost_reports_status_check CHECK (status IN (
    'pending_review', 'open', 'potential_match', 'verification_pending', 'verified',
    'handover_scheduled', 'returned_closed', 'rejected', 'expired', 'disputed'
));

ALTER TABLE found_reports DROP CONSTRAINT IF EXISTS found_reports_status_check;
ALTER TABLE found_reports ADD CONSTRAINT found_reports_status_check CHECK (status IN (
    'pending_review', 'open', 'potential_match', 'verification_pending', 'verified',
    'handover_scheduled', 'returned_closed', 'rejected', 'expired', 'disputed'
));
