"""Organisation & Recovery Network analytics API (Step 9).

Provides real DB-derived venue analytics (scoped to venue owner/staff or admin)
and city-wide network participation overview for admins. Never exposes private
owner contact details or fabricates metrics.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request

from app.api.dependencies import (
    Actor,
    enforce_rate_limit,
    get_container,
    get_current_user,
    require_roles,
)
from app.core.trust_safety import evaluate_venue_reliability

router = APIRouter(prefix="/api/v1", tags=["organisation-network"])


@router.get(
    "/venues/{venue_id}/analytics",
    dependencies=[Depends(enforce_rate_limit("network.venue_analytics", 60, 60))],
)
def get_venue_analytics(
    venue_id: str,
    request: Request,
    actor: Actor = Depends(get_current_user),
) -> dict:
    """Return inventory and reliability metrics for a single venue (owner/staff or admin only)."""
    db = get_container(request).db
    venue = db.fetchone(
        "SELECT id, legal_name, venue_type, city, verification_status, owner_user_id "
        "FROM venues WHERE id = ?",
        (venue_id,),
    )
    if not venue:
        raise HTTPException(status_code=404, detail="Venue not found.")

    is_owner = venue["owner_user_id"] == actor.user_id
    is_admin = actor.role == "admin" and actor.mfa_verified
    is_staff = bool(
        db.fetchone(
            "SELECT id FROM venue_staff WHERE venue_id = ? AND user_id = ? AND status = 'active'",
            (venue_id, actor.user_id),
        )
    )
    if not (is_owner or is_staff or is_admin):
        raise HTTPException(
            status_code=403,
            detail="Only venue owner, active staff, or MFA-verified admin can view analytics.",
        )

    inv_rows = db.fetchall(
        "SELECT status, COUNT(*) AS cnt FROM venue_inventory WHERE venue_id = ? GROUP BY status",
        (venue_id,),
    )
    inventory_by_status = {r["status"]: int(r["cnt"]) for r in inv_rows}
    handed_over = inventory_by_status.get("handed_over", 0)

    dispute_row = db.fetchone(
        """
        SELECT COUNT(*) AS cnt FROM claims c
        JOIN found_reports f ON f.id = c.found_report_id
        WHERE f.venue_id = ? AND c.status = 'disputed'
        """,
        (venue_id,),
    )
    disputes_count = int(dispute_row["cnt"]) if dispute_row else 0

    return {
        "venue_id": venue["id"],
        "legal_name": venue["legal_name"],
        "venue_type": venue["venue_type"],
        "city": venue["city"],
        "verification_status": venue["verification_status"],
        "inventory_total": sum(inventory_by_status.values()),
        "inventory_by_status": inventory_by_status,
        "reliability": evaluate_venue_reliability(
            handovers_completed=handed_over,
            disputes_count=disputes_count,
        ),
    }


@router.get(
    "/admin/network/overview",
    dependencies=[Depends(enforce_rate_limit("network.overview", 60, 60))],
)
def get_network_overview(
    request: Request,
    actor: Actor = Depends(require_roles("admin", "moderator")),
) -> dict:
    """Return city-wide organisation & recovery network metrics from live database counts."""
    db = get_container(request).db
    venue_type_rows = db.fetchall(
        "SELECT venue_type, COUNT(*) AS cnt FROM venues WHERE verification_status = 'verified' GROUP BY venue_type"
    )
    venue_status_rows = db.fetchall(
        "SELECT verification_status, COUNT(*) AS cnt FROM venues GROUP BY verification_status"
    )
    juris_row = db.fetchone(
        "SELECT COUNT(*) AS cnt FROM police_jurisdictions WHERE is_active = TRUE"
    )
    custody_row = db.fetchone("SELECT COUNT(*) AS cnt FROM custody_records")
    matches_row = db.fetchone("SELECT COUNT(*) AS cnt FROM matches")
    lost_row = db.fetchone("SELECT COUNT(*) AS cnt FROM lost_reports")
    found_row = db.fetchone("SELECT COUNT(*) AS cnt FROM found_reports")

    return {
        "verified_venues_by_type": {r["venue_type"]: int(r["cnt"]) for r in venue_type_rows},
        "venues_by_status": {r["verification_status"]: int(r["cnt"]) for r in venue_status_rows},
        "active_police_jurisdictions": int(juris_row["cnt"]) if juris_row else 0,
        "total_custody_records": int(custody_row["cnt"]) if custody_row else 0,
        "total_matches_generated": int(matches_row["cnt"]) if matches_row else 0,
        "total_lost_reports": int(lost_row["cnt"]) if lost_row else 0,
        "total_found_reports": int(found_row["cnt"]) if found_row else 0,
    }
