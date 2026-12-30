"""Trust & safety endpoints: safe meeting points, claim dispute appeals, and advisory fraud signals."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.api.dependencies import (
    Actor,
    enforce_rate_limit,
    get_container,
    require_csrf,
    require_roles,
)
from app.core.security import utcnow
from app.core.trust_safety import (
    evaluate_account_signals,
    evaluate_claim_risk,
    list_safe_meeting_points,
)

router = APIRouter(prefix="/api/v1", tags=["trust-and-safety"])


class DisputeAppealRequest(BaseModel):
    reason: str = Field(..., min_length=10, max_length=500)


class ResolveDisputeRequest(BaseModel):
    decision: Literal["approve_for_handover", "reject_claim"]
    reason: str = Field(..., min_length=10, max_length=500)


@router.get(
    "/safety/meeting-points",
    dependencies=[Depends(enforce_rate_limit("safety.points", 120, 60))],
)
def get_safe_meeting_points(city: str | None = Query(default=None, max_length=80)) -> dict:
    return {
        "meeting_points": list_safe_meeting_points(city=city),
        "safety_tips": [
            "Meet at a verified venue counter or well-lit public location.",
            "Never share your home address, phone number, or bank details in chat.",
            "Never send advance payments or deposits to retrieve an item.",
            "Verify the 6-digit one-time handover code before releasing the item.",
        ],
    }


@router.post(
    "/claims/{claim_id}/dispute",
    dependencies=[Depends(enforce_rate_limit("claims.dispute", 10, 3600))],
)
def open_claim_dispute(
    claim_id: str,
    payload: DisputeAppealRequest,
    request: Request,
    actor: Actor = Depends(require_csrf),
) -> dict:
    container = get_container(request)
    claim = container.db.fetchone(
        """
        SELECT c.id, c.claimant_id, c.status, f.user_id AS finder_id
        FROM claims c
        JOIN matches m ON m.id = c.match_id
        JOIN found_reports f ON f.id = m.found_report_id
        WHERE c.id = ?
        """,
        (claim_id,),
    )
    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found.")
    if actor.user_id not in {claim["claimant_id"], claim["finder_id"]} and actor.role not in {
        "moderator",
        "admin",
    }:
        raise HTTPException(status_code=403, detail="Forbidden: not a party to this claim.")

    now_iso = utcnow().isoformat()
    container.db.execute(
        "UPDATE claims SET status = 'disputed', admin_decision_reason = ?, updated_at = ? WHERE id = ?",
        (payload.reason.strip(), now_iso, claim_id),
    )
    container.audit.log(
        action="claim.dispute_opened",
        resource_type="claim",
        resource_id=claim_id,
        actor_user_id=actor.user_id,
        actor_role=actor.role,
        metadata={},
    )
    return {"claim_id": claim_id, "status": "disputed", "appealed_at": now_iso}


@router.get(
    "/admin/trust/signals/{user_id}",
    dependencies=[Depends(enforce_rate_limit("admin.trust", 60, 60))],
)
def admin_user_trust_signals(
    user_id: str,
    request: Request,
    actor: Actor = Depends(require_roles("moderator", "admin")),
) -> dict:
    """Advisory signals only — NEVER auto-bans or auto-suspends the user."""
    container = get_container(request)
    user = container.db.fetchone("SELECT id, email, status FROM users WHERE id = ?", (user_id,))
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    claims_row = container.db.fetchone(
        "SELECT COUNT(*) AS cnt FROM claims WHERE claimant_id = ?", (user_id,)
    )
    failed_row = container.db.fetchone(
        "SELECT COUNT(*) AS cnt FROM claims WHERE claimant_id = ? AND status IN ('locked_out', 'rejected', 'admin_declined')",
        (user_id,),
    )
    reports_row = container.db.fetchone(
        "SELECT COUNT(*) AS cnt FROM lost_reports WHERE user_id = ? AND status IN ('open', 'potential_match')",
        (user_id,),
    )
    signals = evaluate_account_signals(
        email=str(user["email"]),
        recent_claims_count=int(claims_row["cnt"]) if claims_row else 0,
        failed_claims_count=int(failed_row["cnt"]) if failed_row else 0,
        duplicate_reports_count=int(reports_row["cnt"]) if reports_row else 0,
    )
    # Confirm user status is NEVER mutated by this read-only advisory check
    return {
        "user_id": user_id,
        "account_status": user["status"],
        "auto_ban_applied": False,
        "signals": [
            {
                "code": s.code,
                "severity": s.severity,
                "evidence": s.evidence,
                "requires_human_review": s.requires_human_review,
            }
            for s in signals
        ],
    }


@router.get(
    "/admin/claims/{claim_id}/risk",
    dependencies=[Depends(enforce_rate_limit("admin.claim_risk", 60, 60))],
)
def admin_claim_risk_score(
    claim_id: str,
    request: Request,
    actor: Actor = Depends(require_roles("moderator", "admin")),
) -> dict:
    """Advisory risk scoring & duplicate claimant check for human reviewers (no auto-decisions)."""
    container = get_container(request)
    claim = container.db.fetchone(
        """
        SELECT c.id, c.claimant_id, c.found_report_id, c.attempt_count, c.status, u.email
        FROM claims c
        JOIN users u ON u.id = c.claimant_id
        WHERE c.id = ?
        """,
        (claim_id,),
    )
    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found.")

    dup_row = container.db.fetchone(
        "SELECT COUNT(DISTINCT claimant_id) AS cnt FROM claims WHERE found_report_id = ?",
        (claim["found_report_id"],),
    )
    failed_row = container.db.fetchone(
        """
        SELECT COUNT(*) AS cnt FROM claims
        WHERE claimant_id = ? AND status IN ('locked_out', 'rejected', 'admin_declined')
        """,
        (claim["claimant_id"],),
    )
    total_row = container.db.fetchone(
        "SELECT COUNT(*) AS cnt FROM claims WHERE claimant_id = ?",
        (claim["claimant_id"],),
    )
    assessment = evaluate_claim_risk(
        claimant_email=str(claim["email"]),
        attempt_count=int(claim["attempt_count"] or 0),
        duplicate_claimants_on_item=int(dup_row["cnt"]) if dup_row else 0,
        failed_claims_history=int(failed_row["cnt"]) if failed_row else 0,
        recent_claims_history=int(total_row["cnt"]) if total_row else 0,
    )
    return {
        "claim_id": claim_id,
        "claim_status": claim["status"],
        **assessment,
    }


@router.get(
    "/admin/claims/disputed",
    dependencies=[Depends(enforce_rate_limit("admin.disputed", 60, 60))],
)
def admin_list_disputed_claims(
    request: Request,
    actor: Actor = Depends(require_roles("moderator", "admin")),
) -> dict:
    """List disputed claims awaiting human resolution (no private proof exposed)."""
    container = get_container(request)
    rows = container.db.fetchall(
        """
        SELECT c.id, c.match_id, c.lost_report_id, c.found_report_id, c.status,
               c.attempt_count, c.admin_decision_reason, c.updated_at,
               f.category, f.approx_area_name
        FROM claims c
        JOIN found_reports f ON f.id = c.found_report_id
        WHERE c.status = 'disputed'
        ORDER BY c.updated_at DESC
        LIMIT 100
        """
    )
    return {"disputed_claims": rows}


@router.post(
    "/admin/claims/{claim_id}/resolve-dispute",
    dependencies=[Depends(enforce_rate_limit("admin.resolve_dispute", 30, 60))],
)
def admin_resolve_dispute(
    claim_id: str,
    payload: ResolveDisputeRequest,
    request: Request,
    actor: Actor = Depends(require_roles("moderator", "admin")),
) -> dict:
    """Human moderator/admin resolution for a disputed ownership claim."""
    container = get_container(request)
    claim = container.db.fetchone(
        "SELECT id, claimant_id, status FROM claims WHERE id = ?", (claim_id,)
    )
    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found.")
    if claim["status"] != "disputed":
        raise HTTPException(status_code=400, detail="Only disputed claims can be resolved here.")

    new_status = "verified" if payload.decision == "approve_for_handover" else "admin_declined"
    now_iso = utcnow().isoformat()
    container.db.execute(
        """
        UPDATE claims
        SET status = ?, admin_decision_reason = ?, admin_decided_by = ?,
            admin_decided_at = ?, updated_at = ?
        WHERE id = ?
        """,
        (new_status, payload.reason.strip(), actor.user_id, now_iso, now_iso, claim_id),
    )
    container.audit.log(
        action="claim.dispute_resolved",
        resource_type="claim",
        resource_id=claim_id,
        actor_user_id=actor.user_id,
        actor_role=actor.role,
        metadata={"decision": payload.decision, "new_status": new_status},
    )
    return {
        "claim_id": claim_id,
        "decision": payload.decision,
        "status": new_status,
        "resolved_at": now_iso,
    }


@router.post(
    "/admin/trustguard/checkpoints",
    status_code=201,
    dependencies=[Depends(enforce_rate_limit("admin.trustguard_sign", 20, 60))],
)
def create_trustguard_checkpoint(
    request: Request,
    actor: Actor = Depends(require_roles("admin")),
) -> dict:
    """Create an Ed25519-signed checkpoint of the current append-only audit log head."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from app.services.trustguard import create_audit_checkpoint, generate_ed25519_keypair

    container = get_container(request)
    signing_key = getattr(request.app.state, "trustguard_signing_key", None)
    key_mode = "configured"
    if signing_key is None and container.settings.trustguard_signing_key_pem:
        loaded = serialization.load_pem_private_key(
            container.settings.trustguard_signing_key_pem.encode("ascii"),
            password=None,
        )
        if not isinstance(loaded, Ed25519PrivateKey):
            raise HTTPException(
                status_code=500, detail="Configured TrustGuard key is not an Ed25519 private key."
            )
        signing_key = loaded
        request.app.state.trustguard_signing_key = signing_key
    if signing_key is None:
        if container.settings.is_production:
            raise HTTPException(
                status_code=500,
                detail="FINDIT_TRUSTGUARD_SIGNING_KEY_PEM must be configured in production.",
            )
        signing_key, _ = generate_ed25519_keypair()
        request.app.state.trustguard_signing_key = signing_key
        key_mode = "ephemeral_dev"
    cp = create_audit_checkpoint(container.db, signing_key)
    container.audit.log(
        action="trustguard.checkpoint.created",
        resource_type="audit_checkpoint",
        resource_id=cp["id"],
        actor_user_id=actor.user_id,
        actor_role=actor.role,
        metadata={"checkpoint_seq": cp["checkpoint_seq"], "key_mode": key_mode},
    )
    return {
        **cp,
        "key_mode": key_mode,
        "external_anchor_bundle": {
            "checkpoint_seq": cp["checkpoint_seq"],
            "last_entry_hash": cp["last_entry_hash"],
            "entry_count": cp["entry_count"],
            "signature_hex": cp["signature_hex"],
            "public_key_pem": cp["public_key_pem"],
            "created_at": cp["created_at"],
        },
    }


@router.get(
    "/admin/trustguard/checkpoints",
    dependencies=[Depends(enforce_rate_limit("admin.trustguard_list", 60, 60))],
)
def get_trustguard_checkpoints(
    request: Request,
    actor: Actor = Depends(require_roles("admin")),
) -> dict:
    """List Ed25519-signed audit checkpoints with live signature verification."""
    from app.services.trustguard import list_audit_checkpoints

    container = get_container(request)
    return {"checkpoints": list_audit_checkpoints(container.db)}
