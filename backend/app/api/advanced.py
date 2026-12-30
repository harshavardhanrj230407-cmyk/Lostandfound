"""Step 11 Advanced API: privacy-preserving hotspots, QR/kiosk stations, Evidence Integrity Passport."""

from __future__ import annotations

import hashlib
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.api.dependencies import (
    Actor,
    enforce_rate_limit,
    get_container,
    get_current_user,
    require_roles,
)
from app.core.security import utcnow

router = APIRouter(prefix="/api/v1", tags=["advanced-features"])


class CreateStationRequest(BaseModel):
    station_code: str = Field(..., min_length=3, max_length=40)
    label: str = Field(..., min_length=3, max_length=120)
    station_type: Literal["qr_desk", "esp32_kiosk", "nfc_point"] = "qr_desk"
    locality: str = Field(..., min_length=2, max_length=100)
    city: str = Field(default="Bengaluru", max_length=80)
    venue_id: str | None = Field(default=None, max_length=64)


@router.get(
    "/intelligence/hotspots",
    dependencies=[Depends(enforce_rate_limit("advanced.hotspots", 60, 60))],
)
def get_recovery_hotspots(
    request: Request,
    city: str | None = Query(default="Bengaluru", max_length=80),
    min_count: int = Query(default=2, ge=2, le=20),
) -> dict:
    """Return privacy-preserving aggregated lost-report hotspots (~1.1 km grid, k >= 2)."""
    db = get_container(request).db
    if city:
        rows = db.fetchall(
            "SELECT latitude, longitude, category FROM lost_reports WHERE LOWER(city) = ? AND merged_into_id IS NULL",
            (city.strip().lower(),),
        )
    else:
        rows = db.fetchall(
            "SELECT latitude, longitude, category FROM lost_reports WHERE merged_into_id IS NULL"
        )

    buckets: dict[tuple[float, float], int] = {}
    for r in rows:
        cell = (round(float(r["latitude"]), 2), round(float(r["longitude"]), 2))
        buckets[cell] = buckets.get(cell, 0) + 1

    hotspots = [
        {"lat_cell": lat, "lng_cell": lng, "report_count": count}
        for (lat, lng), count in buckets.items()
        if count >= min_count
    ]
    hotspots.sort(key=lambda h: h["report_count"], reverse=True)
    return {
        "city": city or "all",
        "grid_precision_deg": 0.01,
        "k_anonymity_min": min_count,
        "hotspots": hotspots,
    }


@router.get("/stations", dependencies=[Depends(enforce_rate_limit("advanced.stations", 60, 60))])
def list_recovery_stations(
    request: Request,
    city: str | None = Query(default=None, max_length=80),
) -> dict:
    db = get_container(request).db
    if city:
        rows = db.fetchall(
            """
            SELECT id, station_code, label, station_type, locality, city, venue_id, is_active
            FROM recovery_stations
            WHERE is_active = TRUE AND LOWER(city) = ?
            ORDER BY label ASC
            """,
            (city.strip().lower(),),
        )
    else:
        rows = db.fetchall(
            """
            SELECT id, station_code, label, station_type, locality, city, venue_id, is_active
            FROM recovery_stations
            WHERE is_active = TRUE
            ORDER BY label ASC
            """
        )
    return {"stations": [{**r, "is_active": bool(r["is_active"])} for r in rows]}


@router.post(
    "/stations",
    status_code=201,
    dependencies=[Depends(enforce_rate_limit("advanced.stations_create", 30, 60))],
)
def create_recovery_station(
    payload: CreateStationRequest,
    request: Request,
    actor: Actor = Depends(require_roles("admin")),
) -> dict:
    container = get_container(request)
    code = payload.station_code.strip().upper()
    existing = container.db.fetchone(
        "SELECT id FROM recovery_stations WHERE station_code = ?", (code,)
    )
    if existing:
        raise HTTPException(status_code=409, detail="Station code already exists.")
    sid = str(uuid.uuid4())
    now_iso = utcnow().isoformat()
    container.db.execute(
        """
        INSERT INTO recovery_stations (
            id, station_code, label, station_type, locality, city, venue_id,
            is_active, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, TRUE, ?, ?)
        """,
        (
            sid,
            code,
            payload.label.strip(),
            payload.station_type,
            payload.locality.strip(),
            payload.city.strip(),
            payload.venue_id,
            now_iso,
            now_iso,
        ),
    )
    container.audit.log(
        action="station.created",
        resource_type="recovery_station",
        resource_id=sid,
        actor_user_id=actor.user_id,
        actor_role=actor.role,
        metadata={"station_code": code, "station_type": payload.station_type},
    )
    return {
        "id": sid,
        "station_code": code,
        "label": payload.label.strip(),
        "station_type": payload.station_type,
        "locality": payload.locality.strip(),
        "city": payload.city.strip(),
        "venue_id": payload.venue_id,
        "is_active": True,
    }


@router.get(
    "/reports/lost/{report_id}/passport",
    dependencies=[Depends(enforce_rate_limit("advanced.passport", 60, 60))],
)
def get_evidence_integrity_passport(
    report_id: str,
    request: Request,
    actor: Actor = Depends(get_current_user),
) -> dict:
    """Return a privacy-safe Evidence Integrity Passport (no private proofs or PII)."""
    db = get_container(request).db
    report = db.fetchone(
        "SELECT id, user_id, category, status, approx_area_name, city, created_at "
        "FROM lost_reports WHERE id = ?",
        (report_id,),
    )
    if not report:
        raise HTTPException(status_code=404, detail="Lost report not found.")
    if report["user_id"] != actor.user_id and not (actor.role == "admin" and actor.mfa_verified):
        raise HTTPException(status_code=403, detail="Not authorised to view this passport.")

    routing = db.fetchone(
        "SELECT routing_ref, status, official_case_ref, acknowledged_at "
        "FROM police_routings WHERE lost_report_id = ?",
        (report_id,),
    )
    checkpoint = db.fetchone(
        "SELECT checkpoint_seq, last_entry_hash, created_at "
        "FROM audit_checkpoints ORDER BY checkpoint_seq DESC LIMIT 1"
    )
    canonical = (
        f"findit-passport:v1:{report['id']}:{report['category']}:"
        f"{report['status']}:{report['created_at']}:"
        f"{routing['routing_ref'] if routing else 'NONE'}"
    )
    digest = hashlib.sha256(canonical.encode()).hexdigest()

    return {
        "passport_version": "v1",
        "report_id": report["id"],
        "category": report["category"],
        "status": report["status"],
        "approx_area_name": report["approx_area_name"],
        "city": report["city"],
        "integrity_sha256": digest,
        "policelink": {
            "routing_ref": routing["routing_ref"],
            "status": routing["status"],
            "officially_acknowledged": bool(routing["acknowledged_at"]),
            "official_case_ref": routing.get("official_case_ref"),
        }
        if routing
        else None,
        "latest_audit_checkpoint": {
            "checkpoint_seq": int(checkpoint["checkpoint_seq"]),
            "last_entry_hash": checkpoint["last_entry_hash"],
            "created_at": checkpoint["created_at"],
        }
        if checkpoint
        else None,
        "private_proof_exposed": False,
    }
