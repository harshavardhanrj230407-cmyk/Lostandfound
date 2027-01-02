"""Stage 7: MatchMind Evidence Validator.

Verifies that every generated explanation/claim is grounded in retrieved
EvidenceContext fields, every contradiction is preserved, missing fields remain
UNKNOWN, and no unsupported/auto-approval claims exist.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.services.attribute_verifier import VerificationAnalysis
from app.services.matchmind_decision import MatchDecision
from app.services.rag_retrieval import EvidenceContext

FORBIDDEN_AUTO_APPROVAL_PHRASES = (
    "ownership confirmed",
    "automatically approved",
    "release item immediately",
    "verified owner without review",
)


@dataclass(frozen=True)
class ValidationResult:
    passed: bool
    errors: tuple[str, ...] = ()
    adjusted_decision_state: str | None = None
    verified_claims: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "errors": list(self.errors),
            "adjusted_decision_state": self.adjusted_decision_state,
            "verified_claims": self.verified_claims,
        }


class MatchMindEvidenceValidator:
    """Server-side groundedness and safety validator for MatchMind decisions."""

    ALLOWED_IMAGE_REFS = frozenset({"lost_report.image_embedding", "found_report.image_embedding"})

    @classmethod
    def validate(
        cls,
        *,
        ctx: EvidenceContext,
        analysis: VerificationAnalysis,
        decision: MatchDecision,
        external_claims: list[dict[str, Any]] | None = None,
    ) -> ValidationResult:
        errors: list[str] = []
        verified_claims: list[str] = []

        # 1. Validate every decision claim references a real fact or image embedding
        for claim in decision.claims:
            if not claim.evidence_refs:
                errors.append(f"Claim missing evidence reference: '{claim.claim_text}'")
                continue
            for ref in claim.evidence_refs:
                if ref in cls.ALLOWED_IMAGE_REFS:
                    continue
                fact = ctx.facts.get(ref)
                if fact is None or fact.status == "UNKNOWN":
                    errors.append(
                        f"Claim '{claim.claim_text}' cites missing/UNKNOWN field '{ref}'."
                    )
            lowered = claim.claim_text.lower()
            if any(bad in lowered for bad in FORBIDDEN_AUTO_APPROVAL_PHRASES):
                errors.append(f"Claim contains forbidden auto-approval text: '{claim.claim_text}'")
            verified_claims.append(claim.claim_text)

        # 2. Validate any external/LLM-supplied claims (reject fabricated features)
        for ext in external_claims or []:
            refs = ext.get("evidence_refs") or []
            if not isinstance(refs, list) or not refs:
                errors.append("External claim omitted evidence_refs.")
                continue
            for ref in refs:
                if ref in cls.ALLOWED_IMAGE_REFS:
                    continue
                fact = ctx.facts.get(str(ref))
                if fact is None or fact.status == "UNKNOWN":
                    errors.append(f"Unsupported external claim cites absent field '{ref}'.")

        # 3. Ensure critical contradictions never slip through as strong_candidate
        if (
            analysis.highest_contradiction_severity == "critical"
            and decision.decision_state == "strong_candidate"
        ):
            errors.append("Critical contradiction cannot be classified as strong_candidate.")

        if errors:
            return ValidationResult(
                passed=False,
                errors=tuple(errors),
                adjusted_decision_state="human_review_required",
                verified_claims=[],
            )

        return ValidationResult(
            passed=True,
            errors=(),
            adjusted_decision_state=decision.decision_state,
            verified_claims=verified_claims,
        )
