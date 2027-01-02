"""Stage 6: MatchMind Decision Engine (provisional scoring, abstention & gating)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.services.attribute_verifier import VerificationAnalysis
from app.services.multimodal_verifier import MultimodalAnalysis

PROVISIONAL_SCORE_DISCLAIMER = (
    "Provisional similarity ranking score (not a calibrated ownership probability)."
)


@dataclass(frozen=True)
class EvidenceClaim:
    claim_text: str
    evidence_refs: tuple[str, ...]


@dataclass(frozen=True)
class MatchDecision:
    decision_state: str  # strong_candidate | possible_candidate | insufficient_evidence | low_compatibility | rejected_candidate | human_review_required
    provisional_score: float
    strength_label: str  # Strong | Possible | Weak
    claims: tuple[EvidenceClaim, ...]
    disclaimer: str = PROVISIONAL_SCORE_DISCLAIMER
    abstained: bool = False


class MatchMindDecisionEngine:
    """Combines multimodal, text, geo/time, and contradiction signals into a gated decision."""

    @staticmethod
    def decide(
        *,
        score_total: float,
        score_text: float,
        score_location: float,
        score_time: float,
        analysis: VerificationAnalysis,
        multimodal: MultimodalAnalysis,
        lost: dict[str, Any],
        found: dict[str, Any],
    ) -> MatchDecision:
        claims: list[EvidenceClaim] = []

        for comp in analysis.comparisons:
            if comp.outcome == "CONSISTENT":
                claims.append(
                    EvidenceClaim(
                        claim_text=f"{comp.attribute}: Consistent ({comp.explanation})",
                        evidence_refs=comp.evidence_refs,
                    )
                )
            elif comp.outcome == "PARTIAL":
                claims.append(
                    EvidenceClaim(
                        claim_text=f"{comp.attribute}: Partial alignment ({comp.explanation})",
                        evidence_refs=comp.evidence_refs,
                    )
                )

        if score_text >= 0.45:
            claims.append(
                EvidenceClaim(
                    claim_text=f"description_similarity: {round(score_text * 100)}% lexical/semantic overlap",
                    evidence_refs=("lost_report.description", "found_report.description"),
                )
            )
        if (
            multimodal.has_lost_image
            and multimodal.has_found_image
            and not multimodal.visual_contradiction
        ):
            claims.append(
                EvidenceClaim(
                    claim_text=f"image_similarity: {round(multimodal.score_image * 100)}% visual feature alignment",
                    evidence_refs=("lost_report.image_embedding", "found_report.image_embedding"),
                )
            )

        sev = analysis.highest_contradiction_severity

        # Critical contradictions block automatic strong-match classification
        if sev == "critical":
            has_hard_geo_or_time = any(
                c.attribute in {"temporal", "location", "category"} for c in analysis.contradictions
            )
            state = "rejected_candidate" if has_hard_geo_or_time else "human_review_required"
            return MatchDecision(
                decision_state=state,
                provisional_score=round(min(0.49, score_total), 4),
                strength_label="Weak",
                claims=tuple(claims),
                abstained=(state == "human_review_required"),
            )

        if sev == "strong" or multimodal.visual_contradiction:
            return MatchDecision(
                decision_state="human_review_required",
                provisional_score=round(min(0.69, score_total), 4),
                strength_label="Weak",
                claims=tuple(claims),
                abstained=True,
            )

        # Abstain when evidence is too sparse / vague (short descriptions + missing attributes)
        lost_desc_words = len((lost.get("description") or "").split())
        found_desc_words = len((found.get("description") or "").split())
        if analysis.unknown_count >= 2 and lost_desc_words < 6 and found_desc_words < 6:
            return MatchDecision(
                decision_state="insufficient_evidence",
                provisional_score=round(score_total, 4),
                strength_label="Weak",
                claims=tuple(claims),
                abstained=True,
            )

        if score_total >= 0.78 and analysis.consistent_count >= 3 and sev == "none":
            return MatchDecision(
                decision_state="strong_candidate",
                provisional_score=round(score_total, 4),
                strength_label="Strong",
                claims=tuple(claims),
                abstained=False,
            )

        if score_total >= 0.58 and analysis.consistent_count >= 3:
            return MatchDecision(
                decision_state="possible_candidate",
                provisional_score=round(score_total, 4),
                strength_label="Possible",
                claims=tuple(claims),
                abstained=False,
            )

        return MatchDecision(
            decision_state="low_compatibility",
            provisional_score=round(score_total, 4),
            strength_label="Weak",
            claims=tuple(claims),
            abstained=True,
        )
