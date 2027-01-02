"""PoliceLink API routes with jurisdiction scoping and MFA enforcement."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.api.dependencies import (
    Actor,
    enforce_rate_limit,
    get_client_ip,
    get_container,
    get_current_user,
    require_csrf,
    require_roles,
)
from app.services.policelink_service import PoliceLinkError, PoliceLinkService

router = APIRouter(prefix="/api/v1", tags=["policelink"])


class CreateJurisdictionRequest(BaseModel):
    name: str = Field(..., min_length=3, max_length=160)
    station_code: str = Field(..., min_length=3, max_length=40)
    city: str = Field(..., min_length=2, max_length=80)
    state: str = Field(default="Karnataka", min_length=2, max_length=80)
    country: str = Field(default="India", min_length=2, max_length=80)
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    radius_km: float = Field(default=10.0, gt=0.5, le=100.0)
    contact_email: str = Field(..., min_length=5, max_length=160)
    api_mode: Literal["manual_fallback", "webhook_api"] = "manual_fallback"


class AssignOfficerRequest(BaseModel):
    user_id: str = Field(..., min_length=8, max_length=64)
    jurisdiction_id: str = Field(..., min_length=2, max_length=64)
    badge_ref: str = Field(..., min_length=2, max_length=64)


class UpdateRoutingStatusRequest(BaseModel):
    status: Literal[
        "queued",
        "pending_manual_submission",
        "transmitted",
        "delivery_failed",
        "acknowledged",
        "under_review",
        "info_required",
        "closed",
    ]
    note: str = Field(..., min_length=3, max_length=500)
    official_case_ref: str | None = Field(default=None, max_length=120)


def _require_police_or_admin_mfa(actor: Actor = Depends(require_csrf)) -> Actor:
    if actor.role not in {"police", "admin", "superadmin"}:
        raise HTTPException(status_code=403, detail="Insufficient permissions.")
    if not actor.mfa_verified:
        raise HTTPException(
            status_code=403,
            detail="PoliceLink access requires MFA verification.",
        )
    return actor


@router.get(
    "/police/jurisdictions",
    dependencies=[Depends(enforce_rate_limit("policelink.jurisdictions", 60, 60))],
)
def list_jurisdictions(request: Request) -> dict:
    return {"jurisdictions": PoliceLinkService(get_container(request)).list_jurisdictions()}


@router.post(
    "/police/jurisdictions",
    status_code=201,
    dependencies=[Depends(enforce_rate_limit("policelink.jurisdiction_create", 20, 60))],
)
def create_jurisdiction(
    payload: CreateJurisdictionRequest,
    request: Request,
    actor: Actor = Depends(require_roles("admin")),
) -> dict:
    svc = PoliceLinkService(get_container(request))
    try:
        return svc.create_jurisdiction(
            name=payload.name,
            station_code=payload.station_code,
            city=payload.city,
            state=payload.state,
            country=payload.country,
            latitude=payload.latitude,
            longitude=payload.longitude,
            radius_km=payload.radius_km,
            contact_email=payload.contact_email,
            api_mode=payload.api_mode,
            actor_user_id=actor.user_id,
            ip_address=get_client_ip(request),
        )
    except PoliceLinkError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get(
    "/police/routings/alerts",
    dependencies=[Depends(enforce_rate_limit("policelink.alerts", 60, 60))],
)
def list_routing_alerts(
    request: Request,
    actor: Actor = Depends(_require_police_or_admin_mfa),
) -> dict:
    svc = PoliceLinkService(get_container(request))
    try:
        return {
            "alerts": svc.list_failed_or_queued_routings(
                actor_user_id=actor.user_id,
                actor_role=actor.role,
            )
        }
    except PoliceLinkError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.post(
    "/police/officers",
    status_code=201,
    dependencies=[Depends(enforce_rate_limit("policelink.officers", 20, 60))],
)
def assign_officer(
    payload: AssignOfficerRequest,
    request: Request,
    actor: Actor = Depends(require_roles("admin")),
) -> dict:
    svc = PoliceLinkService(get_container(request))
    try:
        return svc.assign_officer(
            user_id=payload.user_id,
            jurisdiction_id=payload.jurisdiction_id,
            badge_ref=payload.badge_ref,
            actor_user_id=actor.user_id,
            actor_role=actor.role,
            ip_address=get_client_ip(request),
        )
    except PoliceLinkError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get(
    "/police/routings",
    dependencies=[Depends(enforce_rate_limit("policelink.list", 60, 60))],
)
def list_routings(
    request: Request,
    status: str | None = Query(default=None, max_length=40),
    actor: Actor = Depends(_require_police_or_admin_mfa),
) -> dict:
    svc = PoliceLinkService(get_container(request))
    try:
        return {
            "routings": svc.list_routings(
                actor_user_id=actor.user_id,
                actor_role=actor.role,
                status=status,
            )
        }
    except PoliceLinkError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get(
    "/police/routings/{routing_id}",
    dependencies=[Depends(enforce_rate_limit("policelink.detail", 60, 60))],
)
def get_routing_detail(
    routing_id: str,
    request: Request,
    actor: Actor = Depends(_require_police_or_admin_mfa),
) -> dict:
    svc = PoliceLinkService(get_container(request))
    try:
        return svc.get_routing_detail(
            routing_id=routing_id,
            actor_user_id=actor.user_id,
            actor_role=actor.role,
            ip_address=get_client_ip(request),
        )
    except PoliceLinkError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.post(
    "/police/routings/{routing_id}/status",
    dependencies=[Depends(enforce_rate_limit("policelink.update", 30, 60))],
)
def update_routing_status(
    routing_id: str,
    payload: UpdateRoutingStatusRequest,
    request: Request,
    actor: Actor = Depends(_require_police_or_admin_mfa),
) -> dict:
    svc = PoliceLinkService(get_container(request))
    try:
        return svc.update_routing_status(
            routing_id=routing_id,
            actor_user_id=actor.user_id,
            actor_role=actor.role,
            new_status=payload.status,
            note=payload.note,
            official_case_ref=payload.official_case_ref,
            ip_address=get_client_ip(request),
        )
    except PoliceLinkError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.post(
    "/police/routings/{routing_id}/retry",
    dependencies=[Depends(enforce_rate_limit("policelink.retry", 20, 60))],
)
def retry_routing(
    routing_id: str,
    request: Request,
    actor: Actor = Depends(_require_police_or_admin_mfa),
) -> dict:
    svc = PoliceLinkService(get_container(request))
    try:
        return svc.retry_delivery(
            routing_id=routing_id,
            actor_user_id=actor.user_id,
            actor_role=actor.role,
            ip_address=get_client_ip(request),
        )
    except PoliceLinkError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.post(
    "/police/routings/{routing_id}/deliver",
    dependencies=[Depends(enforce_rate_limit("policelink.deliver", 20, 60))],
)
def deliver_webhook_routing(
    routing_id: str,
    request: Request,
    actor: Actor = Depends(_require_police_or_admin_mfa),
) -> dict:
    svc = PoliceLinkService(get_container(request))
    try:
        return svc.deliver_webhook_routing(
            routing_id=routing_id,
            actor_user_id=actor.user_id,
            actor_role=actor.role,
            ip_address=get_client_ip(request),
        )
    except PoliceLinkError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get(
    "/reports/lost/{report_id}/police-routing",
    dependencies=[Depends(enforce_rate_limit("policelink.report", 60, 60))],
)
def get_report_police_routing(
    report_id: str,
    request: Request,
    actor: Actor = Depends(get_current_user),
) -> dict:
    svc = PoliceLinkService(get_container(request))
    try:
        return svc.get_routing_for_lost_report(
            lost_report_id=report_id,
            actor_user_id=actor.user_id,
            actor_role=actor.role,
            actor_mfa=actor.mfa_verified,
        )
    except PoliceLinkError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
