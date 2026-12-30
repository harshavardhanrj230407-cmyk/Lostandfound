# SafeCustody Specification

SafeCustody provides chain-of-custody tracking when a finder deposits a found item at an authorised police desk or verified venue counter.

## Endpoints & UI (`/custody`)

1. **Centre Discovery (`GET /api/v1/custody/centres`)**:
   - Lists city safe meeting points and verified FindIt venues.
2. **Deposit Declaration (`POST /api/v1/custody/deposits`)**:
   - Finder declares deposit with `found_report_id`, `centre_name`, `centre_type`, `locality`, optional `venue_id` (required when `centre_type = "verified_venue"`), and optional `receipt_ref`.
   - Always created with `status = "declared"` and `officially_confirmed = False`.
3. **Authorised Confirmation (`POST /api/v1/custody/deposits/{id}/confirm`)**:
   - Restricted to `venue`, `police` (MFA required), or `admin` (MFA required).
   - **Venue isolation**: A `venue` account can only view or confirm custody records bound to its own verified `venue_id` (`owner_user_id` or active `venue_staff`).
   - **Handover guard**: Marking `handed_over` requires a verified/handover-scheduled/returned claim for that `found_report_id`.
   - Wrapped in `db.transaction()` so `custody_records` and `custody_events` update atomically.
