"""SafeCustody API: centre discovery, honest deposit declarations, and custody confirmation."""

from __future__ import annotations

import secrets
import uuid
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.api.dependencies import (
    Actor,
    enforce_rate_limit,
    get_client_ip,
    get_container,
    get_current_user,
    require_csrf,
)
from app.core.security import utcnow
from app.core.trust_safety import list_safe_meeting_points

router = APIRouter(prefix="/api/v1/custody", tags=["safecustody"])


class DepositDeclarationRequest(BaseModel):
    found_report_id: str = Field(..., min_length=8, max_length=64)
    venue_id: str | None = Field(default=None, max_length=64)
    centre_name: str = Field(..., min_length=3, max_length=160)
    centre_type: Literal[
        "police_station", "verified_venue", "transit_station", "mall", "collection_centre"
    ]
    locality: str = Field(..., min_length=2, max_length=120)
    receipt_ref: str | None = Field(default=None, max_length=120)
    notes: str = Field(default="", max_length=400)


class CustodyConfirmRequest(BaseModel):
    status: Literal["acknowledged", "handed_over", "rejected"]
    note: str = Field(..., min_length=3, max_length=400)
    receipt_ref: str | None = Field(default=None, max_length=120)


def _serialize_record(row: dict) -> dict:
    return {
        "id": row["id"],
        "custody_ref": row["custody_ref"],
        "found_report_id": row["found_report_id"],
        "venue_id": row.get("venue_id"),
        "centre_name": row["centre_name"],
        "centre_type": row["centre_type"],
        "locality": row["locality"],
        "receipt_ref": row.get("receipt_ref"),
        "status": row["status"],
        "officially_confirmed": bool(row["officially_confirmed"]),
        "confirmed_at": row.get("confirmed_at"),
        "notes": row.get("notes") or "",
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _actor_has_venue_custody_access(db: Any, venue_id: str | None, user_id: str) -> bool:
    if not venue_id:
        return False
    venue = db.fetchone(
        "SELECT id, owner_user_id, verification_status FROM venues WHERE id = ?",
        (venue_id,),
    )
    if not venue or venue["verification_status"] != "verified":
        return False
    if venue["owner_user_id"] == user_id:
        return True
    staff = db.fetchone(
        "SELECT id FROM venue_staff WHERE venue_id = ? AND user_id = ? AND status = 'active'",
        (venue_id, user_id),
    )
    return bool(staff)


@router.get("/centres", dependencies=[Depends(enforce_rate_limit("custody.centres", 60, 60))])
def list_custody_centres(
    request: Request,
    city: str | None = Query(default="Bengaluru", max_length=80),
) -> dict:
    """List authorised drop-off centres (safe meeting points + verified venues)."""
    db = get_container(request).db
    points = list_safe_meeting_points(city=city)
    centres = [
        {
            "id": p["id"],
            "name": p["name"],
            "centre_type": p["point_type"],
            "locality": p["locality"],
            "city": p["city"],
            "hours": p["hours"],
            "tip": p["tip"],
        }
        for p in points
    ]
    venue_rows = db.fetchall(
        """
        SELECT id, legal_name, city, locality_id, hours, handover_instructions
        FROM venues
        WHERE verification_status = 'verified'
        ORDER BY legal_name ASC
        LIMIT 50
        """
    )
    for v in venue_rows:
        if city and v["city"].lower() != city.strip().lower():
            continue
        centres.append(
            {
                "id": v["id"],
                "name": v["legal_name"],
                "centre_type": "verified_venue",
                "locality": v.get("locality_id") or v["city"],
                "city": v["city"],
                "hours": v.get("hours") or "",
                "tip": v.get("handover_instructions") or "Verified FindIt venue counter.",
            }
        )
    return {"centres": centres}


@router.post(
    "/deposits",
    status_code=201,
    dependencies=[Depends(enforce_rate_limit("custody.declare", 20, 3600))],
)
def declare_deposit(
    payload: DepositDeclarationRequest,
    request: Request,
    actor: Actor = Depends(require_csrf),
) -> dict:
    """Finder declares item deposit. Never marked officially confirmed until staff confirms."""
    container = get_container(request)
    found = container.db.fetchone(
        "SELECT id, user_id FROM found_reports WHERE id = ?",
        (payload.found_report_id,),
    )
    if not found:
        raise HTTPException(status_code=404, detail="Found report not found.")
    if found["user_id"] != actor.user_id and actor.role not in {"admin", "moderator"}:
        raise HTTPException(status_code=403, detail="Only the finder can declare deposit.")

    bound_venue_id = payload.venue_id.strip() if payload.venue_id else None
    if payload.centre_type == "verified_venue" and not bound_venue_id:
        raise HTTPException(
            status_code=400, detail="venue_id is required for verified_venue custody deposits."
        )
    if bound_venue_id:
        v = container.db.fetchone(
            "SELECT id, verification_status FROM venues WHERE id = ?", (bound_venue_id,)
        )
        if not v or v["verification_status"] != "verified":
            raise HTTPException(status_code=400, detail="Referenced venue is not verified.")

    custody_id = str(uuid.uuid4())
    custody_ref = f"SC-{secrets.token_hex(4).upper()}"
    now_iso = utcnow().isoformat()

    with container.db.transaction() as tx:
        tx.execute(
            """
            INSERT INTO custody_records (
                id, custody_ref, found_report_id, declared_by_user_id, venue_id,
                centre_name, centre_type, locality, receipt_ref,
                status, officially_confirmed, notes, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'declared', FALSE, ?, ?, ?)
            """,
            (
                custody_id,
                custody_ref,
                payload.found_report_id,
                actor.user_id,
                bound_venue_id,
                payload.centre_name.strip(),
                payload.centre_type,
                payload.locality.strip(),
                payload.receipt_ref.strip() if payload.receipt_ref else None,
                payload.notes.strip(),
                now_iso,
                now_iso,
            ),
        )
        tx.execute(
            """
            INSERT INTO custody_events (
                id, custody_id, from_status, to_status, actor_user_id, actor_role,
                event_type, note, created_at
            ) VALUES (?, ?, NULL, 'declared', ?, ?, 'deposit_declared', ?, ?)
            """,
            (
                str(uuid.uuid4()),
                custody_id,
                actor.user_id,
                actor.role,
                "Finder declared deposit. Awaiting authorised staff confirmation.",
                now_iso,
            ),
        )
    container.audit.log(
        action="custody.deposit_declared",
        resource_type="custody_record",
        resource_id=custody_id,
        actor_user_id=actor.user_id,
        actor_role=actor.role,
        ip_address=get_client_ip(request),
        metadata={"custody_ref": custody_ref, "found_report_id": payload.found_report_id},
    )
    row = container.db.fetchone("SELECT * FROM custody_records WHERE id = ?", (custody_id,))
    return _serialize_record(row or {})


@router.get("/mine", dependencies=[Depends(enforce_rate_limit("custody.mine", 60, 60))])
def list_my_custody(request: Request, actor: Actor = Depends(get_current_user)) -> dict:
    db = get_container(request).db
    rows = db.fetchall(
        "SELECT * FROM custody_records WHERE declared_by_user_id = ? ORDER BY created_at DESC LIMIT 50",
        (actor.user_id,),
    )
    return {"deposits": [_serialize_record(r) for r in rows]}


@router.get(
    "/deposits/{custody_id}",
    dependencies=[Depends(enforce_rate_limit("custody.detail", 60, 60))],
)
def get_custody_detail(
    custody_id: str,
    request: Request,
    actor: Actor = Depends(get_current_user),
) -> dict:
    db = get_container(request).db
    row = db.fetchone("SELECT * FROM custody_records WHERE id = ?", (custody_id,))
    if not row:
        raise HTTPException(status_code=404, detail="Custody record not found.")

    is_owner = row["declared_by_user_id"] == actor.user_id
    is_bound_venue = actor.role == "venue" and _actor_has_venue_custody_access(
        db, row.get("venue_id"), actor.user_id
    )
    is_privileged = actor.role in {"police", "moderator", "admin"} and (
        actor.role not in {"police", "admin"} or actor.mfa_verified
    )
    if not (is_owner or is_bound_venue or is_privileged):
        raise HTTPException(status_code=403, detail="Not authorised to view this custody record.")

    events = db.fetchall(
        """
        SELECT id, from_status, to_status, actor_role, event_type, note, created_at
        FROM custody_events WHERE custody_id = ? ORDER BY created_at ASC
        """,
        (custody_id,),
    )
    return {**_serialize_record(row), "events": events}


@router.post(
    "/deposits/{custody_id}/confirm",
    dependencies=[Depends(enforce_rate_limit("custody.confirm", 30, 60))],
)
def confirm_custody(
    custody_id: str,
    payload: CustodyConfirmRequest,
    request: Request,
    actor: Actor = Depends(require_csrf),
) -> dict:
    """Only authorised venue/police/custody_officer/admin accounts can officially confirm custody."""
    if actor.role not in {"venue", "police", "custody_officer", "admin", "superadmin"}:
        raise HTTPException(
            status_code=403,
            detail="Only authorised venue, police, custody officer, or admin accounts can confirm custody.",
        )
    if (
        actor.role in {"police", "custody_officer", "admin", "superadmin"}
        and not actor.mfa_verified
    ):
        raise HTTPException(
            status_code=403, detail="MFA verification is required to confirm custody."
        )

    container = get_container(request)
    row = container.db.fetchone("SELECT * FROM custody_records WHERE id = ?", (custody_id,))
    if not row:
        raise HTTPException(status_code=404, detail="Custody record not found.")

    if actor.role == "venue" and not _actor_has_venue_custody_access(
        container.db, row.get("venue_id"), actor.user_id
    ):
        raise HTTPException(
            status_code=403,
            detail="Venue accounts can only confirm custody records bound to their own verified venue.",
        )

    if payload.status == "handed_over":
        verified_claim = container.db.fetchone(
            """
            SELECT id FROM claims
            WHERE found_report_id = ? AND status IN ('verified', 'handover_scheduled', 'returned_closed')
            LIMIT 1
            """,
            (row["found_report_id"],),
        )
        if not verified_claim:
            raise HTTPException(
                status_code=400,
                detail="Cannot mark handed_over without a verified or handover-scheduled claim.",
            )

    now_iso = utcnow().isoformat()
    officially_confirmed = payload.status in {"acknowledged", "handed_over"}
    receipt = (
        payload.receipt_ref.strip()
        if payload.receipt_ref and payload.receipt_ref.strip()
        else row.get("receipt_ref")
    )
    with container.db.transaction() as tx:
        tx.execute(
            """
            UPDATE custody_records
            SET status = ?, officially_confirmed = ?, receipt_ref = ?,
                confirmed_by_user_id = ?, confirmed_at = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                payload.status,
                officially_confirmed,
                receipt,
                actor.user_id,
                now_iso,
                now_iso,
                custody_id,
            ),
        )
        tx.execute(
            """
            INSERT INTO custody_events (
                id, custody_id, from_status, to_status, actor_user_id, actor_role,
                event_type, note, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, 'custody_confirmed', ?, ?)
            """,
            (
                str(uuid.uuid4()),
                custody_id,
                row["status"],
                payload.status,
                actor.user_id,
                actor.role,
                payload.note.strip(),
                now_iso,
            ),
        )
    container.audit.log(
        action="custody.confirmed",
        resource_type="custody_record",
        resource_id=custody_id,
        actor_user_id=actor.user_id,
        actor_role=actor.role,
        ip_address=get_client_ip(request),
        metadata={
            "custody_ref": row["custody_ref"],
            "status": payload.status,
            "officially_confirmed": bool(officially_confirmed),
        },
    )
    updated = container.db.fetchone("SELECT * FROM custody_records WHERE id = ?", (custody_id,))
    return _serialize_record(updated or {})


class CustodyTransferRequest(BaseModel):
    to_centre_id: str = Field(..., min_length=2, max_length=120)
    transfer_note: str = Field(default="", max_length=300)


@router.post(
    "/deposits/{custody_id}/transfer",
    status_code=201,
    dependencies=[Depends(enforce_rate_limit("custody.transfer", 20, 60))],
)
def initiate_custody_transfer(
    custody_id: str,
    payload: CustodyTransferRequest,
    request: Request,
    actor: Actor = Depends(require_csrf),
) -> dict:
    if actor.role not in {"venue", "police", "custody_officer", "admin", "superadmin"}:
        raise HTTPException(
            status_code=403, detail="Insufficient permissions for custody transfer."
        )
    if (
        actor.role in {"police", "custody_officer", "admin", "superadmin"}
        and not actor.mfa_verified
    ):
        raise HTTPException(status_code=403, detail="MFA verification required.")
    container = get_container(request)
    row = container.db.fetchone("SELECT * FROM custody_records WHERE id = ?", (custody_id,))
    if not row:
        raise HTTPException(status_code=404, detail="Custody record not found.")
    transfer_id = str(uuid.uuid4())
    now_iso = utcnow().isoformat()
    container.db.execute(
        """
        INSERT INTO custody_transfers (
            id, custody_id, from_centre_id, to_centre_id, initiated_by, transfer_note, status, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, 'pending', ?)
        """,
        (
            transfer_id,
            custody_id,
            row.get("collection_centre_id") or row["centre_name"],
            payload.to_centre_id.strip(),
            actor.user_id,
            payload.transfer_note.strip(),
            now_iso,
        ),
    )
    container.audit.log(
        action="custody.transfer.initiated",
        resource_type="custody_transfer",
        resource_id=transfer_id,
        actor_user_id=actor.user_id,
        actor_role=actor.role,
        ip_address=get_client_ip(request),
        metadata={"custody_id": custody_id, "to_centre_id": payload.to_centre_id.strip()},
    )
    return {"id": transfer_id, "custody_id": custody_id, "status": "pending"}


@router.post(
    "/transfers/{transfer_id}/acknowledge",
    dependencies=[Depends(enforce_rate_limit("custody.transfer_ack", 20, 60))],
)
def acknowledge_custody_transfer(
    transfer_id: str,
    request: Request,
    actor: Actor = Depends(require_csrf),
) -> dict:
    if actor.role not in {"venue", "police", "custody_officer", "admin", "superadmin"}:
        raise HTTPException(status_code=403, detail="Insufficient permissions.")
    if (
        actor.role in {"police", "custody_officer", "admin", "superadmin"}
        and not actor.mfa_verified
    ):
        raise HTTPException(status_code=403, detail="MFA verification required.")
    container = get_container(request)
    tr = container.db.fetchone("SELECT * FROM custody_transfers WHERE id = ?", (transfer_id,))
    if not tr:
        raise HTTPException(status_code=404, detail="Custody transfer not found.")
    now_iso = utcnow().isoformat()
    with container.db.transaction() as tx:
        tx.execute(
            """
            UPDATE custody_transfers
            SET status = 'acknowledged', acknowledged_by = ?, acknowledged_at = ?
            WHERE id = ?
            """,
            (actor.user_id, now_iso, transfer_id),
        )
        tx.execute(
            "UPDATE custody_records SET collection_centre_id = ?, updated_at = ? WHERE id = ?",
            (tr["to_centre_id"], now_iso, tr["custody_id"]),
        )
        tx.execute(
            """
            INSERT INTO custody_events (
                id, custody_id, from_status, to_status, actor_user_id, actor_role,
                event_type, note, created_at
            ) VALUES (?, ?, 'acknowledged', 'acknowledged', ?, ?, 'transfer_acknowledged', ?, ?)
            """,
            (
                str(uuid.uuid4()),
                tr["custody_id"],
                actor.user_id,
                actor.role,
                f"Transferred to {tr['to_centre_id']}",
                now_iso,
            ),
        )
    return {"id": transfer_id, "status": "acknowledged", "to_centre_id": tr["to_centre_id"]}
