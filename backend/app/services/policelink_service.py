"""PoliceLink mandatory police-routing service (Rule 3 & Rule 5).

Every valid Lost Report receives a unique, traceable routing reference tied to
its nearest active jurisdiction. Because no official police API is integrated
in this deployment, routing defaults honestly to `manual_fallback` with status
`pending_manual_submission` — an official acknowledgement/case reference is
only recorded when an authorised police officer or admin explicitly confirms it.
"""

from __future__ import annotations

import secrets
import uuid
from typing import Any

from app.core.container import AppContainer
from app.core.geo import haversine_km
from app.core.security import utcnow

ALLOWED_ROUTING_STATUSES = {
    "queued",
    "pending_manual_submission",
    "transmitted",
    "delivery_failed",
    "acknowledged",
    "under_review",
    "info_required",
    "closed",
}

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "queued": {"pending_manual_submission", "transmitted", "delivery_failed", "acknowledged"},
    "pending_manual_submission": {
        "transmitted",
        "delivery_failed",
        "acknowledged",
        "under_review",
        "info_required",
        "closed",
    },
    "transmitted": {"acknowledged", "delivery_failed", "under_review", "info_required"},
    "delivery_failed": {"queued", "pending_manual_submission", "transmitted", "closed"},
    "acknowledged": {"under_review", "info_required", "closed"},
    "under_review": {"info_required", "acknowledged", "closed"},
    "info_required": {"under_review", "acknowledged", "closed"},
    "closed": set(),
}


class PoliceLinkError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class PoliceLinkService:
    def __init__(self, container: AppContainer) -> None:
        self._c = container

    def list_jurisdictions(self) -> list[dict[str, Any]]:
        rows = self._c.db.fetchall(
            """
            SELECT id, name, station_code, city, state, country, locality_id,
                   latitude, longitude, radius_km, api_mode, is_active
            FROM police_jurisdictions
            WHERE is_active = TRUE
            ORDER BY name ASC
            """
        )
        return [{**r, "is_active": bool(r["is_active"])} for r in rows]

    def create_jurisdiction(
        self,
        *,
        name: str,
        station_code: str,
        city: str,
        state: str,
        country: str,
        latitude: float,
        longitude: float,
        radius_km: float,
        contact_email: str,
        api_mode: str,
        actor_user_id: str,
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        code = station_code.strip().upper()
        existing = self._c.db.fetchone(
            "SELECT id FROM police_jurisdictions WHERE station_code = ?", (code,)
        )
        if existing:
            raise PoliceLinkError("Station code already exists.", status_code=409)
        jid = f"ps-{code.lower()}"
        now_iso = utcnow().isoformat()
        self._c.db.execute(
            """
            INSERT INTO police_jurisdictions (
                id, name, station_code, city, state, country,
                latitude, longitude, radius_km, contact_email, api_mode, is_active,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, TRUE, ?, ?)
            """,
            (
                jid,
                name.strip(),
                code,
                city.strip(),
                state.strip(),
                country.strip(),
                latitude,
                longitude,
                radius_km,
                contact_email.strip().lower(),
                api_mode,
                now_iso,
                now_iso,
            ),
        )
        self._c.audit.log(
            action="policelink.jurisdiction.created",
            resource_type="police_jurisdiction",
            resource_id=jid,
            actor_user_id=actor_user_id,
            actor_role="admin",
            ip_address=ip_address,
            metadata={"station_code": code, "city": city.strip()},
        )
        row = self._c.db.fetchone("SELECT * FROM police_jurisdictions WHERE id = ?", (jid,))
        return {**(row or {}), "is_active": True}

    def list_failed_or_queued_routings(
        self, *, actor_user_id: str, actor_role: str
    ) -> list[dict[str, Any]]:
        """Return delivery failure alerts & retry queue items scoped by jurisdiction."""
        clauses = ["pr.status IN ('delivery_failed', 'queued')"]
        params: list[Any] = []
        if actor_role == "police":
            jid = self._officer_jurisdiction(actor_user_id)
            if not jid:
                raise PoliceLinkError(
                    "No active police jurisdiction assigned to this account.", status_code=403
                )
            clauses.append("pr.jurisdiction_id = ?")
            params.append(jid)
        where_sql = " AND ".join(clauses)
        rows = self._c.db.fetchall(
            f"""
            SELECT pr.*, pj.name AS jurisdiction_name, pj.station_code
            FROM police_routings pr
            LEFT JOIN police_jurisdictions pj ON pj.id = pr.jurisdiction_id
            WHERE {where_sql}
            ORDER BY pr.updated_at DESC
            LIMIT 100
            """,  # nosec B608 - fixed parameterized clauses.
            params,
        )
        return [self._serialize_routing(r) for r in rows]

    def find_jurisdiction_for_location(
        self,
        lat: float,
        lng: float,
        city: str | None = None,
        state: str | None = None,
        district: str | None = None,
    ) -> dict[str, Any] | None:
        candidates = self._c.db.fetchall(
            "SELECT * FROM police_jurisdictions WHERE is_active = TRUE AND verified = TRUE"
        )
        if not candidates:
            return None
        state_norm = (state or "").strip().lower()
        if state_norm:
            candidates = [
                j for j in candidates if (j.get("state") or "").strip().lower() == state_norm
            ]
            if not candidates:
                return None
        dist_norm = (district or "").strip().lower()
        city_norm = (city or "").strip().lower()
        scored: list[tuple[int, int, float, dict[str, Any]]] = []
        for j in candidates:
            dist_km = haversine_km(lat, lng, float(j["latitude"]), float(j["longitude"]))
            radius_km = float(j.get("radius_km") or 10.0)
            district_match = (
                0 if (dist_norm and (j.get("district") or "").strip().lower() == dist_norm) else 1
            )
            city_match = 0 if (city_norm and j["city"].strip().lower() == city_norm) else 1
            if dist_km <= radius_km or district_match == 0 or city_match == 0:
                scored.append((district_match, city_match, dist_km, j))
        if not scored:
            return None
        scored.sort(key=lambda item: (item[0], item[1], item[2]))
        return scored[0][3]

    def route_lost_report(
        self,
        *,
        lost_report_id: str,
        lat: float,
        lng: float,
        city: str | None = "Bengaluru",
        state: str | None = "Karnataka",
        district: str | None = None,
        actor_user_id: str | None = None,
        actor_role: str = "user",
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        """Idempotently create a traceable PoliceLink routing record for a Lost Report."""
        existing = self._c.db.fetchone(
            """
            SELECT pr.*, pj.name AS jurisdiction_name, pj.station_code
            FROM police_routings pr
            LEFT JOIN police_jurisdictions pj ON pj.id = pr.jurisdiction_id
            WHERE pr.lost_report_id = ?
            """,
            (lost_report_id,),
        )
        if existing:
            return self._serialize_routing(existing)

        jurisdiction = self.find_jurisdiction_for_location(
            lat, lng, city=city, state=state, district=district
        )
        routing_id = str(uuid.uuid4())
        now_iso = utcnow().isoformat()

        if not jurisdiction:
            routing_ref = f"PL-MANUAL-{secrets.token_hex(4).upper()}"
            mode = "manual_fallback"
            initial_status = "queued"
            routing_stage = "manual_review_required"
            jurisdiction_id = None
            idem_key = f"pl-{lost_report_id}-{secrets.token_hex(4)}"
            note = (
                f"No verified police station covers {district or city or 'location'}, {state or 'India'}. "
                "Queued for manual handling (never cross-state routed)."
            )
        else:
            routing_ref = (
                f"PL-{jurisdiction['station_code'].split('-')[-1]}-{secrets.token_hex(4).upper()}"
            )
            mode = jurisdiction["api_mode"]
            initial_status = "pending_manual_submission" if mode == "manual_fallback" else "queued"
            routing_stage = "internally_routed"
            jurisdiction_id = jurisdiction["id"]
            idem_key = f"pl-{lost_report_id}-{jurisdiction_id}"
            note = (
                "Assigned to verified local jurisdiction. Manual authorised submission required "
                "(no official police API integrated)."
                if mode == "manual_fallback"
                else "Queued for authorised webhook API delivery."
            )

        self._c.db.execute(
            """
            INSERT INTO police_routings (
                id, lost_report_id, jurisdiction_id, routing_ref, transmission_mode,
                routing_stage, status, delivery_attempts, idempotency_key, state, district,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?)
            """,
            (
                routing_id,
                lost_report_id,
                jurisdiction_id,
                routing_ref,
                mode,
                routing_stage,
                initial_status,
                idem_key,
                state,
                district,
                now_iso,
                now_iso,
            ),
        )
        self._record_event(
            routing_id=routing_id,
            from_status=None,
            to_status=initial_status,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            event_type="routed",
            note=note,
        )
        self._c.audit.log(
            action="policelink.routed",
            resource_type="police_routing",
            resource_id=routing_id,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            ip_address=ip_address,
            metadata={
                "lost_report_id": lost_report_id,
                "jurisdiction_id": jurisdiction_id,
                "routing_ref": routing_ref,
                "routing_stage": routing_stage,
                "status": initial_status,
            },
        )
        row = self._c.db.fetchone(
            """
            SELECT pr.*, pj.name AS jurisdiction_name, pj.station_code
            FROM police_routings pr
            LEFT JOIN police_jurisdictions pj ON pj.id = pr.jurisdiction_id
            WHERE pr.id = ?
            """,
            (routing_id,),
        )
        return self._serialize_routing(row or {})

    def assign_officer(
        self,
        *,
        user_id: str,
        jurisdiction_id: str,
        badge_ref: str,
        actor_user_id: str,
        actor_role: str,
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        user = self._c.db.fetchone("SELECT id, role FROM users WHERE id = ?", (user_id,))
        if not user:
            raise PoliceLinkError("User not found.", status_code=404)
        if user["role"] != "police":
            raise PoliceLinkError("User must have role 'police' to be assigned.", status_code=400)
        juris = self._c.db.fetchone(
            "SELECT id, name FROM police_jurisdictions WHERE id = ? AND is_active = TRUE",
            (jurisdiction_id,),
        )
        if not juris:
            raise PoliceLinkError("Active police jurisdiction not found.", status_code=404)

        now_iso = utcnow().isoformat()
        existing = self._c.db.fetchone(
            "SELECT id FROM police_officers WHERE user_id = ?", (user_id,)
        )
        if existing:
            self._c.db.execute(
                """
                UPDATE police_officers
                SET jurisdiction_id = ?, badge_ref = ?, is_active = TRUE, updated_at = ?
                WHERE user_id = ?
                """,
                (jurisdiction_id, badge_ref.strip(), now_iso, user_id),
            )
            oid = existing["id"]
        else:
            oid = str(uuid.uuid4())
            self._c.db.execute(
                """
                INSERT INTO police_officers (
                    id, user_id, jurisdiction_id, badge_ref, is_active, created_at, updated_at
                ) VALUES (?, ?, ?, ?, TRUE, ?, ?)
                """,
                (oid, user_id, jurisdiction_id, badge_ref.strip(), now_iso, now_iso),
            )
        self._c.audit.log(
            action="policelink.officer.assigned",
            resource_type="police_officer",
            resource_id=oid,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            ip_address=ip_address,
            metadata={"user_id": user_id, "jurisdiction_id": jurisdiction_id},
        )
        return {
            "id": oid,
            "user_id": user_id,
            "jurisdiction_id": jurisdiction_id,
            "jurisdiction_name": juris["name"],
            "badge_ref": badge_ref.strip(),
        }

    def _officer_jurisdiction(self, user_id: str) -> str | None:
        row = self._c.db.fetchone(
            "SELECT jurisdiction_id FROM police_officers WHERE user_id = ? AND is_active = TRUE",
            (user_id,),
        )
        return row["jurisdiction_id"] if row else None

    def list_routings(
        self,
        *,
        actor_user_id: str,
        actor_role: str,
        status: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if actor_role == "police":
            jid = self._officer_jurisdiction(actor_user_id)
            if not jid:
                raise PoliceLinkError(
                    "No active police jurisdiction assigned to this account.", status_code=403
                )
            clauses.append("pr.jurisdiction_id = ?")
            params.append(jid)
        if status:
            clauses.append("pr.status = ?")
            params.append(status.strip())
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self._c.db.fetchall(
            f"""
            SELECT pr.*, pj.name AS jurisdiction_name, pj.station_code,
                   lr.category, lr.title, lr.approx_area_name, lr.lost_at
            FROM police_routings pr
            JOIN police_jurisdictions pj ON pj.id = pr.jurisdiction_id
            JOIN lost_reports lr ON lr.id = pr.lost_report_id
            {where_sql}
            ORDER BY pr.created_at DESC
            LIMIT 200
            """,  # nosec B608 - clauses are fixed parameterized SQL fragments.
            params,
        )
        return [
            {
                **self._serialize_routing(r),
                "category": r["category"],
                "report_title": r["title"],
                "approx_area_name": r["approx_area_name"],
                "lost_at": r["lost_at"],
            }
            for r in rows
        ]

    def get_routing_for_lost_report(
        self,
        *,
        lost_report_id: str,
        actor_user_id: str,
        actor_role: str,
        actor_mfa: bool,
    ) -> dict[str, Any]:
        report = self._c.db.fetchone(
            "SELECT id, user_id FROM lost_reports WHERE id = ?", (lost_report_id,)
        )
        if not report:
            raise PoliceLinkError("Lost report not found.", status_code=404)

        row = self._c.db.fetchone(
            """
            SELECT pr.*, pj.name AS jurisdiction_name, pj.station_code
            FROM police_routings pr
            JOIN police_jurisdictions pj ON pj.id = pr.jurisdiction_id
            WHERE pr.lost_report_id = ?
            """,
            (lost_report_id,),
        )
        if not row:
            raise PoliceLinkError(
                "No police routing record found for this report.", status_code=404
            )

        is_owner = report["user_id"] == actor_user_id
        is_admin = actor_role == "admin" and actor_mfa
        is_juris_police = (
            actor_role == "police"
            and actor_mfa
            and self._officer_jurisdiction(actor_user_id) == row["jurisdiction_id"]
        )
        if not (is_owner or is_admin or is_juris_police):
            raise PoliceLinkError(
                "Not authorised to view this police routing record.", status_code=403
            )

        events = self._c.db.fetchall(
            """
            SELECT id, from_status, to_status, actor_role, event_type, note, created_at
            FROM police_routing_events
            WHERE routing_id = ?
            ORDER BY created_at ASC
            """,
            (row["id"],),
        )
        return {**self._serialize_routing(row), "events": events}

    def get_routing_detail(
        self,
        *,
        routing_id: str,
        actor_user_id: str,
        actor_role: str,
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        row = self._c.db.fetchone(
            """
            SELECT pr.*, pj.name AS jurisdiction_name, pj.station_code,
                   lr.category, lr.title, lr.description, lr.approx_area_name,
                   lr.lost_at, lr.status AS report_status
            FROM police_routings pr
            JOIN police_jurisdictions pj ON pj.id = pr.jurisdiction_id
            JOIN lost_reports lr ON lr.id = pr.lost_report_id
            WHERE pr.id = ?
            """,
            (routing_id,),
        )
        if not row:
            raise PoliceLinkError("Police routing record not found.", status_code=404)

        if actor_role == "police":
            jid = self._officer_jurisdiction(actor_user_id)
            if jid != row["jurisdiction_id"]:
                raise PoliceLinkError(
                    "Access denied: routing belongs to a different jurisdiction.", status_code=403
                )

        events = self._c.db.fetchall(
            """
            SELECT id, from_status, to_status, actor_role, event_type, note, created_at
            FROM police_routing_events
            WHERE routing_id = ?
            ORDER BY created_at ASC
            """,
            (routing_id,),
        )
        self._c.audit.log(
            action="policelink.routing.viewed",
            resource_type="police_routing",
            resource_id=routing_id,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            ip_address=ip_address,
            metadata={"routing_ref": row["routing_ref"]},
        )
        return {
            **self._serialize_routing(row),
            "report_summary": {
                "category": row["category"],
                "title": row["title"],
                "description": row["description"],
                "approx_area_name": row["approx_area_name"],
                "lost_at": row["lost_at"],
                "report_status": row["report_status"],
            },
            "events": events,
        }

    def update_routing_status(
        self,
        *,
        routing_id: str,
        actor_user_id: str,
        actor_role: str,
        new_status: str,
        note: str,
        official_case_ref: str | None = None,
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        if new_status not in ALLOWED_ROUTING_STATUSES:
            raise PoliceLinkError("Invalid routing status.", status_code=400)
        row = self._c.db.fetchone(
            """
            SELECT pr.*, lr.user_id AS report_owner_id, pj.name AS jurisdiction_name, pj.station_code
            FROM police_routings pr
            JOIN lost_reports lr ON lr.id = pr.lost_report_id
            JOIN police_jurisdictions pj ON pj.id = pr.jurisdiction_id
            WHERE pr.id = ?
            """,
            (routing_id,),
        )
        if not row:
            raise PoliceLinkError("Police routing record not found.", status_code=404)
        if actor_role == "police":
            jid = self._officer_jurisdiction(actor_user_id)
            if jid != row["jurisdiction_id"]:
                raise PoliceLinkError(
                    "Access denied: routing belongs to a different jurisdiction.", status_code=403
                )
        old_status = row["status"]
        if new_status != old_status and new_status not in ALLOWED_TRANSITIONS.get(
            old_status, set()
        ):
            raise PoliceLinkError(
                f"Cannot transition routing from '{old_status}' to '{new_status}'.",
                status_code=400,
            )

        now_iso = utcnow().isoformat()
        ack_by = row["acknowledged_by"]
        ack_at = row["acknowledged_at"]
        if new_status == "acknowledged" and ack_at is None:
            ack_by = actor_user_id
            ack_at = now_iso
        case_ref = (
            official_case_ref.strip()
            if official_case_ref and official_case_ref.strip()
            else row["official_case_ref"]
        )

        self._c.db.execute(
            """
            UPDATE police_routings
            SET status = ?, acknowledged_by = ?, acknowledged_at = ?,
                official_case_ref = ?, updated_at = ?
            WHERE id = ?
            """,
            (new_status, ack_by, ack_at, case_ref, now_iso, routing_id),
        )
        self._record_event(
            routing_id=routing_id,
            from_status=old_status,
            to_status=new_status,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            event_type="status_updated",
            note=note.strip(),
        )
        self._c.audit.log(
            action="policelink.status_updated",
            resource_type="police_routing",
            resource_id=routing_id,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            ip_address=ip_address,
            metadata={
                "routing_ref": row["routing_ref"],
                "from_status": old_status,
                "to_status": new_status,
                "has_official_case_ref": bool(case_ref),
            },
        )
        if new_status in {"acknowledged", "under_review", "info_required", "closed"}:
            self._c.db.execute(
                """
                INSERT INTO notifications (id, user_id, kind, title, body, link_path, created_at)
                VALUES (?, ?, 'police_routing', ?, ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    row["report_owner_id"],
                    f"PoliceLink update ({row['routing_ref']})",
                    f"Status updated to {new_status.replace('_', ' ')} at {row['jurisdiction_name']}.",
                    f"/reports/lost/{row['lost_report_id']}",
                    now_iso,
                ),
            )
        updated = self._c.db.fetchone(
            """
            SELECT pr.*, pj.name AS jurisdiction_name, pj.station_code
            FROM police_routings pr
            JOIN police_jurisdictions pj ON pj.id = pr.jurisdiction_id
            WHERE pr.id = ?
            """,
            (routing_id,),
        )
        return self._serialize_routing(updated or {})

    def retry_delivery(
        self,
        *,
        routing_id: str,
        actor_user_id: str,
        actor_role: str,
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        row = self._c.db.fetchone(
            """
            SELECT pr.*, pj.name AS jurisdiction_name, pj.station_code
            FROM police_routings pr
            JOIN police_jurisdictions pj ON pj.id = pr.jurisdiction_id
            WHERE pr.id = ?
            """,
            (routing_id,),
        )
        if not row:
            raise PoliceLinkError("Police routing record not found.", status_code=404)
        if (
            actor_role == "police"
            and self._officer_jurisdiction(actor_user_id) != row["jurisdiction_id"]
        ):
            raise PoliceLinkError(
                "Access denied: routing belongs to a different jurisdiction.", status_code=403
            )
        now_iso = utcnow().isoformat()
        next_status = (
            "pending_manual_submission"
            if row["transmission_mode"] == "manual_fallback"
            else "queued"
        )
        attempts = int(row["delivery_attempts"]) + 1
        self._c.db.execute(
            """
            UPDATE police_routings
            SET status = ?, delivery_attempts = ?, updated_at = ?
            WHERE id = ?
            """,
            (next_status, attempts, now_iso, routing_id),
        )
        self._record_event(
            routing_id=routing_id,
            from_status=row["status"],
            to_status=next_status,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            event_type="retry_requested",
            note=(
                "Retry recorded; no official police API configured, keeping manual fallback queue."
                if row["transmission_mode"] == "manual_fallback"
                else "Re-queued for webhook delivery."
            ),
        )
        self._c.audit.log(
            action="policelink.retry",
            resource_type="police_routing",
            resource_id=routing_id,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            ip_address=ip_address,
            metadata={"routing_ref": row["routing_ref"], "attempts": attempts},
        )
        updated = self._c.db.fetchone(
            """
            SELECT pr.*, pj.name AS jurisdiction_name, pj.station_code
            FROM police_routings pr
            JOIN police_jurisdictions pj ON pj.id = pr.jurisdiction_id
            WHERE pr.id = ?
            """,
            (routing_id,),
        )
        return self._serialize_routing(updated or {})

    def _record_event(
        self,
        *,
        routing_id: str,
        from_status: str | None,
        to_status: str,
        actor_user_id: str | None,
        actor_role: str,
        event_type: str,
        note: str,
    ) -> None:
        self._c.db.execute(
            """
            INSERT INTO police_routing_events (
                id, routing_id, from_status, to_status, actor_user_id, actor_role,
                event_type, note, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid.uuid4()),
                routing_id,
                from_status,
                to_status,
                actor_user_id,
                actor_role,
                event_type,
                note,
                utcnow().isoformat(),
            ),
        )

    def deliver_webhook_routing(
        self,
        routing_id: str,
        actor_user_id: str | None = None,
        actor_role: str = "system",
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        """Deliver a webhook_api police routing with idempotency key, attempt log, and retry."""
        row = self._c.db.fetchone(
            """
            SELECT pr.*, pj.webhook_url, pj.name AS jurisdiction_name, pj.station_code
            FROM police_routings pr
            LEFT JOIN police_jurisdictions pj ON pj.id = pr.jurisdiction_id
            WHERE pr.id = ?
            """,
            (routing_id,),
        )
        if not row:
            raise PoliceLinkError("Routing record not found.", status_code=404)
        if row["transmission_mode"] != "webhook_api" or not row.get("webhook_url"):
            raise PoliceLinkError(
                "Webhook delivery is only available for webhook_api jurisdictions with a configured URL.",
                status_code=400,
            )

        from datetime import timedelta

        import httpx

        attempt_no = int(row["delivery_attempts"]) + 1
        idem_key = row.get("idempotency_key") or f"pl-{row['id']}"
        now = utcnow()
        now_iso = now.isoformat()
        payload = {
            "routing_ref": row["routing_ref"],
            "lost_report_id": row["lost_report_id"],
            "station_code": row.get("station_code"),
            "state": row.get("state"),
            "district": row.get("district"),
        }

        http_status: int | None = None
        resp_excerpt: str | None = None
        err_msg: str | None = None
        delivered = False

        try:
            r = httpx.post(
                row["webhook_url"],
                json=payload,
                headers={"Idempotency-Key": idem_key, "User-Agent": "FindIt-PoliceLink/1.0"},
                timeout=8.0,
            )
            http_status = r.status_code
            resp_excerpt = r.text[:200]
            delivered = 200 <= r.status_code < 300
            if not delivered:
                err_msg = f"HTTP {r.status_code}"
        except httpx.HTTPError as exc:
            err_msg = str(exc)[:200]

        self._c.db.execute(
            """
            INSERT INTO police_delivery_attempts (
                id, routing_id, attempt_no, idempotency_key, target_url,
                http_status, response_excerpt, error_message, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid.uuid4()),
                routing_id,
                attempt_no,
                idem_key,
                row["webhook_url"],
                http_status,
                resp_excerpt,
                err_msg,
                now_iso,
            ),
        )

        new_status = "transmitted" if delivered else "delivery_failed"
        new_stage = (
            "awaiting_acknowledgement"
            if delivered
            else row.get("routing_stage") or "internally_routed"
        )
        next_retry = (
            None if delivered else (now + timedelta(minutes=min(60, 2**attempt_no))).isoformat()
        )
        self._c.db.execute(
            """
            UPDATE police_routings
            SET status = ?, routing_stage = ?, delivery_attempts = ?, last_error = ?,
                next_retry_at = ?, updated_at = ?
            WHERE id = ?
            """,
            (new_status, new_stage, attempt_no, err_msg, next_retry, now_iso, routing_id),
        )
        self._record_event(
            routing_id=routing_id,
            from_status=row["status"],
            to_status=new_status,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            event_type="webhook_delivered" if delivered else "webhook_failed",
            note=f"Attempt #{attempt_no}: {'OK' if delivered else err_msg}",
        )
        if not delivered:
            admins = self._c.db.fetchall(
                "SELECT id FROM users WHERE role IN ('admin', 'superadmin') AND status = 'active'"
            )
            for adm in admins:
                self._c.db.execute(
                    """
                    INSERT INTO notifications (id, user_id, kind, title, body, link_path, created_at)
                    VALUES (?, ?, 'policelink_alert', ?, ?, '/police', ?)
                    """,
                    (
                        str(uuid.uuid4()),
                        adm["id"],
                        f"PoliceLink delivery failed ({row['routing_ref']})",
                        f"Attempt #{attempt_no} failed: {err_msg}",
                        now_iso,
                    ),
                )
        updated = self._c.db.fetchone(
            """
            SELECT pr.*, pj.name AS jurisdiction_name, pj.station_code
            FROM police_routings pr
            LEFT JOIN police_jurisdictions pj ON pj.id = pr.jurisdiction_id
            WHERE pr.id = ?
            """,
            (routing_id,),
        )
        return self._serialize_routing(updated or {})

    @staticmethod
    def _serialize_routing(row: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": row["id"],
            "lost_report_id": row["lost_report_id"],
            "jurisdiction_id": row.get("jurisdiction_id"),
            "jurisdiction_name": row.get("jurisdiction_name")
            or "Unserved jurisdiction (queued for manual handling)",
            "station_code": row.get("station_code") or "MANUAL-QUEUE",
            "routing_ref": row["routing_ref"],
            "transmission_mode": row["transmission_mode"],
            "routing_stage": row.get("routing_stage") or "internally_routed",
            "status": row["status"],
            "delivery_attempts": int(row["delivery_attempts"]),
            "last_error": row.get("last_error"),
            "next_retry_at": row.get("next_retry_at"),
            "state": row.get("state"),
            "district": row.get("district"),
            "acknowledged_at": row.get("acknowledged_at"),
            "official_case_ref": row.get("official_case_ref"),
            "officially_acknowledged": bool(row.get("acknowledged_at")),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }
