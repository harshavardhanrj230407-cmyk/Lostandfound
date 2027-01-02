"""Matching results, blind notifications, and manual/periodic matching endpoints."""

from __future__ import annotations

import json
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.api.dependencies import (
    Actor,
    enforce_rate_limit,
    get_container,
    get_current_user,
    require_csrf,
    require_roles,
)
from app.core.security import is_valid_uuid, utcnow
from app.services.matching import MatchingEngine
from app.services.matchmind_decision import PROVISIONAL_SCORE_DISCLAIMER

router = APIRouter(prefix="/api/v1", tags=["matching"])


class MatchReviewRequest(BaseModel):
    outcome: Literal["confirmed", "dismissed", "wrong"]
    note: str = Field(default="", max_length=300)


class NotificationPreferencesRequest(BaseModel):
    email_match_leads: bool = True
    email_claims: bool = True
    email_handover: bool = True
    web_push_enabled: bool = False


@router.get("/matches/mine", dependencies=[Depends(enforce_rate_limit("matches.mine", 60, 60))])
def list_my_matches(request: Request, actor: Actor = Depends(get_current_user)) -> dict:
    engine = MatchingEngine(get_container(request))
    return {"matches": engine.list_matches_for_user(actor.user_id)}


@router.get(
    "/matches/{match_id}/evidence",
    dependencies=[Depends(enforce_rate_limit("matches.evidence", 60, 60))],
)
def get_match_evidence(
    match_id: str,
    request: Request,
    actor: Actor = Depends(get_current_user),
) -> dict:
    """Return privacy-safe, provenance-tagged RAG evidence & contradictions for a match."""
    if not is_valid_uuid(match_id):
        raise HTTPException(status_code=404, detail="Match not found.")
    db = get_container(request).db
    row = db.fetchone(
        """
        SELECT m.*, l.user_id AS owner_id
        FROM matches m
        JOIN lost_reports l ON l.id = m.lost_report_id
        WHERE m.id = ?
        """,
        (match_id,),
    )
    if not row:
        raise HTTPException(status_code=404, detail="Match not found.")
    if row["owner_id"] != actor.user_id and actor.role not in {"moderator", "admin", "superadmin"}:
        raise HTTPException(
            status_code=403, detail="Forbidden: cannot access another user's match."
        )

    ev = db.fetchone(
        """
        SELECT attribute_comparisons_json, contradictions_json, multimodal_analysis_json,
               validation_result_json, engine_version, created_at
        FROM match_evidence_records
        WHERE match_id = ?
        ORDER BY created_at DESC
        LIMIT 1
        """,
        (match_id,),
    )

    def _parse(val: object, default: object) -> object:
        if isinstance(val, str):
            try:
                return json.loads(val)
            except ValueError:
                return default
        return val if val is not None else default

    return {
        "match_id": match_id,
        "decision_state": row.get("decision_state") or "possible_candidate",
        "provisional_score": float(row["score_total"]),
        "is_provisional_score": bool(row.get("is_provisional_score", True)),
        "provisional_disclaimer": PROVISIONAL_SCORE_DISCLAIMER,
        "validation_passed": bool(row.get("validation_passed", True)),
        "model_version": row.get("model_version"),
        "embedding_model_id": row.get("embedding_model_id"),
        "llm_provider": row.get("llm_provider"),
        "prompt_version": row.get("prompt_version"),
        "attribute_comparisons": _parse(ev.get("attribute_comparisons_json") if ev else None, []),
        "contradictions": _parse(ev.get("contradictions_json") if ev else None, []),
        "multimodal_analysis": _parse(ev.get("multimodal_analysis_json") if ev else None, {}),
        "validation_result": _parse(ev.get("validation_result_json") if ev else None, {}),
    }


@router.get(
    "/admin/matches/review-queue",
    dependencies=[Depends(enforce_rate_limit("admin.matches.queue", 60, 60))],
)
def list_matches_review_queue(
    request: Request,
    actor: Actor = Depends(require_roles("moderator", "admin", "superadmin")),
) -> dict:
    db = get_container(request).db
    rows = db.fetchall(
        """
        SELECT m.id, m.lost_report_id, m.found_report_id, m.score_total, m.decision_state,
               m.validation_passed, m.review_state, m.created_at
        FROM matches m
        WHERE m.decision_state = 'human_review_required'
           OR m.validation_passed = FALSE
        ORDER BY m.created_at DESC
        LIMIT 50
        """
    )
    return {"matches": rows}


class HumanMatchReviewRequest(BaseModel):
    decision: Literal["confirmed", "dismissed", "wrong", "needs_info"]
    trigger_reason: str = Field(default="manual_review", min_length=2, max_length=120)
    note: str = Field(default="", max_length=400)


@router.post(
    "/admin/matches/{match_id}/human-review",
    dependencies=[Depends(enforce_rate_limit("admin.matches.review", 30, 60))],
)
def submit_human_match_review(
    match_id: str,
    payload: HumanMatchReviewRequest,
    request: Request,
    actor: Actor = Depends(require_roles("moderator", "admin", "superadmin")),
) -> dict:
    if not is_valid_uuid(match_id):
        raise HTTPException(status_code=404, detail="Match not found.")
    container = get_container(request)
    row = container.db.fetchone("SELECT id FROM matches WHERE id = ?", (match_id,))
    if not row:
        raise HTTPException(status_code=404, detail="Match not found.")
    now_iso = utcnow().isoformat()
    rev_id = str(uuid.uuid4())
    new_state = (
        "possible_candidate"
        if payload.decision == "confirmed"
        else (
            "rejected_candidate"
            if payload.decision in {"dismissed", "wrong"}
            else "human_review_required"
        )
    )
    container.db.execute(
        """
        INSERT INTO match_human_reviews (
            id, match_id, reviewer_user_id, reviewer_role, trigger_reason, decision, note, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            rev_id,
            match_id,
            actor.user_id,
            actor.role,
            payload.trigger_reason.strip(),
            payload.decision,
            payload.note.strip(),
            now_iso,
        ),
    )
    container.db.execute(
        """
        UPDATE matches
        SET decision_state = ?, review_state = ?, reviewed_by = ?, reviewed_at = ?, review_note = ?, updated_at = ?
        WHERE id = ?
        """,
        (
            new_state,
            "confirmed"
            if payload.decision == "confirmed"
            else ("dismissed" if payload.decision == "dismissed" else "pending"),
            actor.user_id,
            now_iso,
            payload.note.strip(),
            now_iso,
            match_id,
        ),
    )
    container.audit.log(
        action="matching.human_review.recorded",
        resource_type="match",
        resource_id=match_id,
        actor_user_id=actor.user_id,
        actor_role=actor.role,
        metadata={"decision": payload.decision, "new_decision_state": new_state},
    )
    return {"review_id": rev_id, "match_id": match_id, "decision_state": new_state}


@router.post(
    "/matches/{match_id}/review",
    dependencies=[Depends(enforce_rate_limit("matches.review", 30, 60))],
)
def review_match_outcome(
    match_id: str,
    payload: MatchReviewRequest,
    request: Request,
    actor: Actor = Depends(require_csrf),
) -> dict:
    container = get_container(request)
    engine = MatchingEngine(container)
    try:
        res = engine.record_match_outcome(
            match_id=match_id,
            actor_user_id=actor.user_id,
            actor_role=actor.role,
            outcome=payload.outcome,
            note=payload.note,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    container.audit.log(
        action=f"matching.review.{payload.outcome}",
        resource_type="match",
        resource_id=match_id,
        actor_user_id=actor.user_id,
        actor_role=actor.role,
        metadata={},
    )
    return res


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


@router.get("/matches/models")
def get_matchmind_models(
    request: Request,
    actor: Actor = Depends(require_roles("moderator", "admin")),
) -> dict:
    """Inspect active local MatchMind model version, honest eval metrics, and feedback counts."""
    from app.services.matchmind import load_active_model

    db = get_container(request).db
    active = load_active_model()
    fb_rows = db.fetchall(
        "SELECT outcome, COUNT(*) AS count FROM matchmind_feedback GROUP BY outcome"
    )
    feedback_counts = {r["outcome"]: int(r["count"]) for r in fb_rows}
    registered = db.fetchall(
        "SELECT version, backend, dataset_size, is_active, created_at FROM matchmind_model_versions ORDER BY created_at DESC LIMIT 20"
    )
    return {
        "active_model": active.to_dict() if active else None,
        "feedback_counts": feedback_counts,
        "registered_versions": registered,
        "human_review_required": True,
    }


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


@router.get(
    "/notifications/preferences",
    dependencies=[Depends(enforce_rate_limit("notifications.prefs", 60, 60))],
)
def get_notification_preferences(
    request: Request, actor: Actor = Depends(get_current_user)
) -> dict:
    db = get_container(request).db
    row = db.fetchone(
        "SELECT email_match_leads, email_claims, email_handover, web_push_enabled "
        "FROM notification_preferences WHERE user_id = ?",
        (actor.user_id,),
    )
    if not row:
        return {
            "email_match_leads": True,
            "email_claims": True,
            "email_handover": True,
            "web_push_enabled": False,
        }
    return {
        "email_match_leads": bool(row["email_match_leads"]),
        "email_claims": bool(row["email_claims"]),
        "email_handover": bool(row["email_handover"]),
        "web_push_enabled": bool(row["web_push_enabled"]),
    }


@router.put(
    "/notifications/preferences",
    dependencies=[Depends(enforce_rate_limit("notifications.prefs", 30, 60))],
)
def update_notification_preferences(
    payload: NotificationPreferencesRequest,
    request: Request,
    actor: Actor = Depends(require_csrf),
) -> dict:
    db = get_container(request).db
    now_iso = utcnow().isoformat()
    existing = db.fetchone(
        "SELECT user_id FROM notification_preferences WHERE user_id = ?", (actor.user_id,)
    )
    if existing:
        db.execute(
            """
            UPDATE notification_preferences
            SET email_match_leads = ?, email_claims = ?, email_handover = ?,
                web_push_enabled = ?, updated_at = ?
            WHERE user_id = ?
            """,
            (
                payload.email_match_leads,
                payload.email_claims,
                payload.email_handover,
                payload.web_push_enabled,
                now_iso,
                actor.user_id,
            ),
        )
    else:
        db.execute(
            """
            INSERT INTO notification_preferences (
                user_id, email_match_leads, email_claims, email_handover,
                web_push_enabled, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                actor.user_id,
                payload.email_match_leads,
                payload.email_claims,
                payload.email_handover,
                payload.web_push_enabled,
                now_iso,
            ),
        )
    return payload.model_dump()
