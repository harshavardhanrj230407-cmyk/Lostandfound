# PoliceLink Specification

PoliceLink ensures every valid Lost Report enters a traceable police-routing workflow (Rule 3) while never fabricating official police acknowledgements (Rule 5).

## Workflow

1. **Automatic Routing (`POST /api/v1/reports/lost`)**:
   - Assigns the report to the nearest active jurisdiction (`police_jurisdictions`) using Haversine distance + city preference.
   - Generates a unique reference (`PL-<CODE>-<HEX>`).
   - Defaults to `transmission_mode = "manual_fallback"` and `status = "pending_manual_submission"` with `officially_acknowledged = False`.
2. **Jurisdiction Management (Admin + MFA)**:
   - `GET /api/v1/police/jurisdictions` — list active jurisdictions.
   - `POST /api/v1/police/jurisdictions` — register new police stations/jurisdictions in any city.
   - `POST /api/v1/police/officers` — bind a `police` user to a specific jurisdiction.
3. **Officer Review (`/police`, MFA Required)**:
   - `GET /api/v1/police/routings` & `GET /api/v1/police/routings/alerts` — strictly scoped to the officer's assigned jurisdiction (`403` across jurisdictions).
   - `POST /api/v1/police/routings/{id}/status` — only an authorised officer in that jurisdiction (or MFA-verified admin) can mark `acknowledged` and record an `official_case_ref`.
   - Every status change writes to `police_routing_events`, `audit_logs`, and notifies the report owner.
