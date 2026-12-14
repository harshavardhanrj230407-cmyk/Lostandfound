"""Matching results, blind notifications, and manual/periodic matching endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from app.api.dependencies import (
    Actor,
    enforce_rate_limit,
    get_container,
    get_current_user,
    require_csrf,
    require_roles,
)
from app.core.security import utcnow
from app.services.matching import MatchingEngine

router = APIRouter(prefix="/api/v1", tags=["matching"])


@router.get("/matches/mine", dependencies=[Depends(enforce_rate_limit("matches.mine", 60, 60))])
def list_my_matches(request: Request, actor: Actor = Depends(get_current_user)) -> dict:
    engine = MatchingEngine(get_container(request))
    return {"matches": engine.list_matches_for_user(actor.user_id)}


@router.post("/matches/rerun")
def trigger_rematch_all(
    request: Request,
    actor: Actor = Depends(require_roles("moderator", "admin")),
) -> dict:
    container = get_container(request)
    engine = MatchingEngine(container)
    count = engine.run_all_open()
    container.audit.log(
        action="matching.rerun_all",
        resource_type="matching_job",
        resource_id="batch",
        actor_user_id=actor.user_id,
        actor_role=actor.role,
        metadata={"matches_processed": count},
    )
    return {"matches_processed": count}


@router.get(
    "/notifications", dependencies=[Depends(enforce_rate_limit("notifications.list", 60, 60))]
)
def list_notifications(request: Request, actor: Actor = Depends(get_current_user)) -> dict:
    db = get_container(request).db
    rows = db.fetchall(
        "SELECT id, kind, title, body, link_path, read_at, created_at FROM notifications WHERE user_id = ? ORDER BY created_at DESC LIMIT 50",
        (actor.user_id,),
    )
    return {"notifications": rows}


@router.post(
    "/notifications/{notification_id}/read",
    dependencies=[Depends(enforce_rate_limit("notifications.read", 60, 60))],
)
def mark_notification_read(
    notification_id: str,
    request: Request,
    actor: Actor = Depends(require_csrf),
) -> dict:
    db = get_container(request).db
    db.execute(
        "UPDATE notifications SET read_at = ? WHERE id = ? AND user_id = ?",
        (utcnow().isoformat(), notification_id, actor.user_id),
    )
    return {"read": True}
