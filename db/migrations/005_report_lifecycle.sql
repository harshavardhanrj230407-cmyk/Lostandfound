-- FindIt Step 1 Migration: Canonical Report Lifecycle Statuses
-- Migration: 005_report_lifecycle.sql
-- Adds full lifecycle states while keeping legacy states valid for backwards compatibility.
-- Reversible via 005_report_lifecycle_down.sql.

ALTER TABLE lost_reports DROP CONSTRAINT IF EXISTS lost_reports_status_check;
ALTER TABLE lost_reports ADD CONSTRAINT lost_reports_status_check CHECK (status IN (
    -- Legacy states (preserved for backwards compatibility)
    'pending_review', 'open', 'potential_match', 'verification_pending', 'verified',
    'handover_scheduled', 'returned_closed', 'rejected', 'expired', 'disputed',
    -- Canonical FindIt lifecycle states
    'submitted', 'matching', 'possible_match', 'ownership_verification',
    'recovered', 'closed', 'no_match', 'under_review', 'info_required'
));

ALTER TABLE found_reports DROP CONSTRAINT IF EXISTS found_reports_status_check;
ALTER TABLE found_reports ADD CONSTRAINT found_reports_status_check CHECK (status IN (
    -- Legacy states (preserved for backwards compatibility)
    'pending_review', 'open', 'potential_match', 'verification_pending', 'verified',
    'handover_scheduled', 'returned_closed', 'rejected', 'expired', 'disputed',
    -- Canonical FindIt lifecycle states
    'submitted', 'matching', 'possible_match', 'ownership_verification',
    'recovered', 'closed', 'no_match', 'under_review', 'info_required'
));
