"""Trust & safety signals for human moderation (NO automatic bans).

Produces explainable signals and flags for moderator review, plus city safe
handover meeting points. Never suspends, bans, or rejects a user automatically.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

DISPOSABLE_EMAIL_DOMAINS = {
    "mailinator.com",
    "tempmail.com",
    "guerrillamail.com",
    "10minutemail.com",
    "throwaway.email",
    "trashmail.com",
}

SAFE_MEETING_POINTS: list[dict[str, Any]] = [
    {
        "id": "smp-majestic-police",
        "city": "Bengaluru",
        "name": "KSR Bengaluru Railway Police Help Desk",
        "point_type": "police_station",
        "locality": "Majestic",
        "hours": "24/7 staffed",
        "tip": "Meet inside the well-lit concourse near the help desk.",
    },
    {
        "id": "smp-jayanagar-metro",
        "city": "Bengaluru",
        "name": "Jayanagar Metro Station Customer Care Counter",
        "point_type": "transit_station",
        "locality": "Jayanagar",
        "hours": "05:30 - 23:00",
        "tip": "Use the ticketed concourse counter under CCTV coverage.",
    },
    {
        "id": "smp-indiranagar-metro",
        "city": "Bengaluru",
        "name": "Indiranagar Metro Station Security Desk",
        "point_type": "transit_station",
        "locality": "Indiranagar",
        "hours": "05:30 - 23:00",
        "tip": "Verify the 6-digit handover code before handing over the item.",
    },
    {
        "id": "smp-mg-road-mall",
        "city": "Bengaluru",
        "name": "MG Road / Church Street Public Concierge Desk",
        "point_type": "mall",
        "locality": "MG Road",
        "hours": "10:00 - 21:00",
        "tip": "Never send advance payments or share home addresses.",
    },
]


@dataclass(frozen=True)
class FraudSignal:
    code: str
    severity: str  # 'low' | 'medium' | 'high'
    evidence: str
    requires_human_review: bool = True


def evaluate_account_signals(
    *,
    email: str,
    recent_claims_count: int = 0,
    failed_claims_count: int = 0,
    duplicate_reports_count: int = 0,
) -> list[FraudSignal]:
    """Generate explainable advisory signals for moderators. Never auto-bans."""
    signals: list[FraudSignal] = []
    domain = email.split("@")[-1].strip().lower() if "@" in email else ""
    if domain in DISPOSABLE_EMAIL_DOMAINS:
        signals.append(
            FraudSignal(
                code="disposable_email_domain",
                severity="medium",
                evidence=f"Account uses disposable email domain ({domain}).",
            )
        )
    if recent_claims_count >= 5:
        signals.append(
            FraudSignal(
                code="high_claim_velocity",
                severity="medium",
                evidence=f"{recent_claims_count} claims submitted recently; review for spam claiming.",
            )
        )
    if failed_claims_count >= 3:
        signals.append(
            FraudSignal(
                code="repeated_failed_claims",
                severity="high",
                evidence=f"{failed_claims_count} failed ownership verifications recorded.",
            )
        )
    if duplicate_reports_count >= 2:
        signals.append(
            FraudSignal(
                code="possible_duplicate_listings",
                severity="low",
                evidence=f"{duplicate_reports_count} similar active reports from this account.",
            )
        )
    return signals


def evaluate_venue_reliability(
    *,
    handovers_completed: int,
    disputes_count: int,
    avg_response_hours: float | None = None,
) -> dict[str, Any]:
    """Compute transparent advisory reliability summary for a venue."""
    total = max(1, handovers_completed + disputes_count)
    dispute_rate = round(disputes_count / total, 3)
    return {
        "handovers_completed": handovers_completed,
        "disputes_count": disputes_count,
        "dispute_rate": dispute_rate,
        "avg_response_hours": round(avg_response_hours, 1)
        if avg_response_hours is not None
        else None,
        "human_review_recommended": dispute_rate >= 0.25 and disputes_count >= 2,
    }


def list_safe_meeting_points(city: str | None = None) -> list[dict[str, Any]]:
    if not city:
        return SAFE_MEETING_POINTS
    low = city.strip().lower()
    return [p for p in SAFE_MEETING_POINTS if p["city"].lower() == low]


def evaluate_claim_risk(
    *,
    claimant_email: str,
    attempt_count: int = 0,
    duplicate_claimants_on_item: int = 0,
    failed_claims_history: int = 0,
    recent_claims_history: int = 0,
) -> dict[str, Any]:
    """Compute an explainable ADVISORY risk score for human claim reviewers.

    Never auto-rejects, auto-approves, or auto-bans. Every elevated risk score
    must be reviewed by a human verifier (owner, verified venue, or admin).
    """
    score = 0
    reasons: list[dict[str, Any]] = []

    domain = claimant_email.split("@")[-1].strip().lower() if "@" in claimant_email else ""
    if domain in DISPOSABLE_EMAIL_DOMAINS:
        score += 25
        reasons.append(
            {
                "code": "disposable_email_domain",
                "points": 25,
                "evidence": f"Claimant uses disposable email domain ({domain}).",
            }
        )
    if duplicate_claimants_on_item >= 2:
        pts = min(40, 20 * (duplicate_claimants_on_item - 1))
        score += pts
        reasons.append(
            {
                "code": "duplicate_claimants_on_item",
                "points": pts,
                "evidence": (
                    f"{duplicate_claimants_on_item} distinct accounts have claimed this found item."
                ),
            }
        )
    if attempt_count >= 2:
        score += 20
        reasons.append(
            {
                "code": "multiple_verification_attempts",
                "points": 20,
                "evidence": f"{attempt_count} ownership verification attempts recorded on this claim.",
            }
        )
    if failed_claims_history >= 2:
        score += 25
        reasons.append(
            {
                "code": "prior_failed_claims",
                "points": 25,
                "evidence": f"{failed_claims_history} prior failed/rejected claims on this account.",
            }
        )
    if recent_claims_history >= 5:
        score += 15
        reasons.append(
            {
                "code": "high_claim_velocity",
                "points": 15,
                "evidence": f"{recent_claims_history} total claims submitted by this account.",
            }
        )

    bounded = min(100, score)
    level = "high" if bounded >= 60 else "medium" if bounded >= 25 else "low"
    return {
        "risk_score": bounded,
        "risk_level": level,
        "duplicate_claimants_on_item": duplicate_claimants_on_item,
        "reasons": reasons,
        "requires_human_review": bounded >= 25,
        "auto_decision_applied": False,
    }
