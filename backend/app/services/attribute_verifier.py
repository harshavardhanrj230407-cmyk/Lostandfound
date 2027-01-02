"""Stage 3 (Structured Attribute Verification) & Stage 4 (Contradiction Detection).

Compares Lost vs Found evidence with strict provenance, keeps missing attributes
as UNKNOWN (never positive confirmation), handles semantic synonyms without
overriding physical contradictions, and classifies contradictions by severity.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, ClassVar

from app.core.geo import haversine_km
from app.services.embeddings import normalize_tokens
from app.services.rag_retrieval import EvidenceContext

SYNONYM_GROUPS: tuple[tuple[str, ...], ...] = (
    ("backpack", "bag", "rucksack", "satchel", "tote"),
    ("laptop compartment", "laptop pocket", "laptop sleeve"),
    ("mobile phone", "smartphone", "cellphone", "phone"),
    ("wireless earbuds", "bluetooth earphones", "earbuds", "earphones"),
    ("wallet", "billfold", "purse", "cardholder"),
    ("keychain", "keyring", "key fob"),
)

CONFLICTING_COLOR_GROUPS: tuple[set[str], ...] = (
    {"black", "charcoal", "ebony"},
    {"white", "ivory", "cream"},
    {"red", "crimson", "scarlet", "maroon"},
    {"blue", "navy", "cobalt", "cyan"},
    {"green", "olive", "emerald"},
    {"yellow", "gold"},
    {"brown", "tan", "beige"},
    {"silver", "gray"},
    {"pink", "rose"},
    {"orange"},
    {"purple", "violet"},
)


@dataclass(frozen=True)
class AttributeComparison:
    attribute: str
    lost_value: str | None
    found_value: str | None
    outcome: str  # "CONSISTENT" | "PARTIAL" | "CONFLICT" | "UNKNOWN"
    evidence_refs: tuple[str, ...]
    explanation: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "attribute": self.attribute,
            "lost_value": self.lost_value,
            "found_value": self.found_value,
            "outcome": self.outcome,
            "evidence_refs": list(self.evidence_refs),
            "explanation": self.explanation,
        }


@dataclass(frozen=True)
class Contradiction:
    attribute: str
    lost_value: str | None
    found_value: str | None
    severity: str  # "critical" | "strong" | "possible" | "none" | "insufficient_information"
    evidence_refs: tuple[str, ...]
    explanation: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "attribute": self.attribute,
            "lost_value": self.lost_value,
            "found_value": self.found_value,
            "severity": self.severity,
            "evidence_refs": list(self.evidence_refs),
            "explanation": self.explanation,
        }


@dataclass
class VerificationAnalysis:
    comparisons: list[AttributeComparison] = field(default_factory=list)
    contradictions: list[Contradiction] = field(default_factory=list)
    semantic_matches: list[str] = field(default_factory=list)
    highest_contradiction_severity: str = "none"
    unknown_count: int = 0
    consistent_count: int = 0


def _color_group(val: str | None) -> int | None:
    if not val:
        return None
    toks = set(normalize_tokens(val))
    for idx, grp in enumerate(CONFLICTING_COLOR_GROUPS):
        if toks & grp:
            return idx
    return None


def _parse_dt(iso_str: str | None) -> datetime | None:
    if not iso_str:
        return None
    try:
        dt = datetime.fromisoformat(iso_str)
        return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt
    except ValueError:
        return None


class StructuredAttributeVerifier:
    """Stage 3: Granular attribute comparison with explicit UNKNOWN handling."""

    @staticmethod
    def verify(
        lost: dict[str, Any],
        found: dict[str, Any],
        ctx: EvidenceContext,
    ) -> list[AttributeComparison]:
        comparisons: list[AttributeComparison] = []

        # 1. Category
        l_cat = ctx.facts["lost_report.category"].raw_value
        f_cat = ctx.facts["found_report.category"].raw_value
        if l_cat and f_cat:
            same = l_cat.lower() == f_cat.lower()
            comparisons.append(
                AttributeComparison(
                    attribute="category",
                    lost_value=l_cat,
                    found_value=f_cat,
                    outcome="CONSISTENT" if same else "CONFLICT",
                    evidence_refs=("lost_report.category", "found_report.category"),
                    explanation=(
                        f"Both reports specify category '{l_cat}'."
                        if same
                        else f"Category mismatch: '{l_cat}' vs '{f_cat}'."
                    ),
                )
            )
        else:
            comparisons.append(
                AttributeComparison(
                    attribute="category",
                    lost_value=l_cat,
                    found_value=f_cat,
                    outcome="UNKNOWN",
                    evidence_refs=("lost_report.category", "found_report.category"),
                    explanation="Category missing on one or both reports.",
                )
            )

        # 2. Color
        l_col = ctx.facts["lost_report.color"].raw_value
        f_col = ctx.facts["found_report.color"].raw_value
        if l_col and f_col:
            lg, fg = _color_group(l_col), _color_group(f_col)
            if lg is not None and fg is not None:
                outcome = "CONSISTENT" if lg == fg else "CONFLICT"
            else:
                lt, ft = set(normalize_tokens(l_col)), set(normalize_tokens(f_col))
                outcome = "CONSISTENT" if (lt & ft) else "CONFLICT"
            comparisons.append(
                AttributeComparison(
                    attribute="color",
                    lost_value=l_col,
                    found_value=f_col,
                    outcome=outcome,
                    evidence_refs=("lost_report.color", "found_report.color"),
                    explanation=(
                        f"Reported colour matches ('{l_col}' vs '{f_col}')."
                        if outcome == "CONSISTENT"
                        else f"Colour conflict: lost '{l_col}' vs found '{f_col}'."
                    ),
                )
            )
        else:
            comparisons.append(
                AttributeComparison(
                    attribute="color",
                    lost_value=l_col,
                    found_value=f_col,
                    outcome="UNKNOWN",
                    evidence_refs=("lost_report.color", "found_report.color"),
                    explanation="Colour not specified on both reports (UNKNOWN).",
                )
            )

        # 3. Brand
        l_brand = ctx.facts["lost_report.brand"].raw_value
        f_brand = ctx.facts["found_report.brand"].raw_value
        if l_brand and f_brand:
            lt, ft = set(normalize_tokens(l_brand)), set(normalize_tokens(f_brand))
            outcome = "CONSISTENT" if (lt & ft) else "CONFLICT"
            comparisons.append(
                AttributeComparison(
                    attribute="brand",
                    lost_value=l_brand,
                    found_value=f_brand,
                    outcome=outcome,
                    evidence_refs=("lost_report.brand", "found_report.brand"),
                    explanation=(
                        f"Brand matches ('{l_brand}' vs '{f_brand}')."
                        if outcome == "CONSISTENT"
                        else f"Brand conflict: lost '{l_brand}' vs found '{f_brand}'."
                    ),
                )
            )
        else:
            comparisons.append(
                AttributeComparison(
                    attribute="brand",
                    lost_value=l_brand,
                    found_value=f_brand,
                    outcome="UNKNOWN",
                    evidence_refs=("lost_report.brand", "found_report.brand"),
                    explanation="Brand is unknown on at least one report.",
                )
            )

        # 4. Distinguishing features / marks + semantic synonyms across descriptions
        l_marks = ctx.facts["lost_report.distinguishing_marks"].raw_value
        f_marks = ctx.facts["found_report.distinguishing_marks"].raw_value
        l_text = " ".join(
            p for p in [lost.get("title"), lost.get("description"), l_marks] if p
        ).lower()
        f_text = " ".join(p for p in [found.get("description"), f_marks] if p).lower()
        if l_marks and f_marks:
            lt, ft = set(normalize_tokens(l_marks)), set(normalize_tokens(f_marks))
            overlap = lt & ft
            comparisons.append(
                AttributeComparison(
                    attribute="distinguishing_marks",
                    lost_value=l_marks,
                    found_value=f_marks,
                    outcome="CONSISTENT" if overlap else "PARTIAL",
                    evidence_refs=(
                        "lost_report.distinguishing_marks",
                        "found_report.distinguishing_marks",
                    ),
                    explanation=(
                        f"Shared distinguishing feature tokens: {', '.join(sorted(overlap)[:5])}."
                        if overlap
                        else "Distinctive marks differ in phrasing; requires human review."
                    ),
                )
            )
        else:
            # Check if semantic phrase equivalence exists in descriptions
            syn_hits = [
                grp[0]
                for grp in SYNONYM_GROUPS
                if any(term in l_text for term in grp) and any(term in f_text for term in grp)
            ]
            comparisons.append(
                AttributeComparison(
                    attribute="distinguishing_marks",
                    lost_value=l_marks,
                    found_value=f_marks,
                    outcome="PARTIAL" if syn_hits else "UNKNOWN",
                    evidence_refs=(
                        "lost_report.description",
                        "found_report.description",
                    ),
                    explanation=(
                        f"Semantic phrase alignment detected ({', '.join(syn_hits)})."
                        if syn_hits
                        else "Distinguishing marks missing on at least one report (UNKNOWN)."
                    ),
                )
            )

        # 5. Temporal compatibility
        l_dt = _parse_dt(lost.get("lost_at"))
        f_dt = _parse_dt(found.get("found_at"))
        if l_dt and f_dt:
            if f_dt < l_dt:
                comparisons.append(
                    AttributeComparison(
                        attribute="temporal",
                        lost_value=lost.get("lost_at"),
                        found_value=found.get("found_at"),
                        outcome="CONFLICT",
                        evidence_refs=("lost_report.lost_at", "found_report.found_at"),
                        explanation="Found timestamp precedes the reported lost timestamp.",
                    )
                )
            else:
                delta_h = (f_dt - l_dt).total_seconds() / 3600.0
                comparisons.append(
                    AttributeComparison(
                        attribute="temporal",
                        lost_value=lost.get("lost_at"),
                        found_value=found.get("found_at"),
                        outcome="CONSISTENT",
                        evidence_refs=("lost_report.lost_at", "found_report.found_at"),
                        explanation=f"Found {delta_h:.1f} hours after reported loss.",
                    )
                )

        # 6. Geographic plausibility (India-wide state + haversine distance)
        dist_km = haversine_km(
            float(lost["latitude"]),
            float(lost["longitude"]),
            float(found["latitude"]),
            float(found["longitude"]),
        )
        radius_km = float(lost.get("search_radius_km") or 10.0)
        l_state = (lost.get("state") or "").strip().lower()
        f_state = (found.get("state") or "").strip().lower()
        geo_conflict = (bool(l_state and f_state and l_state != f_state)) or (dist_km > radius_km)
        comparisons.append(
            AttributeComparison(
                attribute="location",
                lost_value=lost.get("approx_area_name"),
                found_value=found.get("approx_area_name"),
                outcome="CONFLICT" if geo_conflict else "CONSISTENT",
                evidence_refs=("lost_report.location", "found_report.location"),
                explanation=(
                    f"Geographically implausible ({dist_km:.1f} km apart, state '{lost.get('state')}' vs '{found.get('state')}')."
                    if geo_conflict
                    else f"Locations compatible ({dist_km:.1f} km apart, within {radius_km:.1f} km)."
                ),
            )
        )
        return comparisons


class ContradictionDetector:
    """Stage 4: Deterministic contradiction detection with severity classification."""

    SEVERITY_RANK: ClassVar[dict[str, int]] = {
        "none": 0,
        "insufficient_information": 1,
        "possible": 2,
        "strong": 3,
        "critical": 4,
    }

    @classmethod
    def detect(
        cls,
        comparisons: list[AttributeComparison],
        *,
        image_category_conflict: bool = False,
    ) -> VerificationAnalysis:
        contradictions: list[Contradiction] = []
        unknown_count = 0
        consistent_count = 0
        max_sev = "none"

        for comp in comparisons:
            if comp.outcome == "CONSISTENT":
                consistent_count += 1
                continue
            if comp.outcome == "UNKNOWN":
                unknown_count += 1
                continue
            if comp.outcome == "CONFLICT":
                if comp.attribute in {"category", "color", "temporal", "location"}:
                    sev = "critical"
                elif comp.attribute == "brand":
                    sev = "strong"
                else:
                    sev = "possible"
                contradictions.append(
                    Contradiction(
                        attribute=comp.attribute,
                        lost_value=comp.lost_value,
                        found_value=comp.found_value,
                        severity=sev,
                        evidence_refs=comp.evidence_refs,
                        explanation=comp.explanation,
                    )
                )
                if cls.SEVERITY_RANK[sev] > cls.SEVERITY_RANK[max_sev]:
                    max_sev = sev

        if image_category_conflict:
            contradictions.append(
                Contradiction(
                    attribute="visual_image",
                    lost_value="lost_image",
                    found_value="found_image",
                    severity="critical",
                    evidence_refs=("lost_report.image_embedding", "found_report.image_embedding"),
                    explanation="Visual image features indicate incompatible item appearance/category.",
                )
            )
            max_sev = "critical"

        return VerificationAnalysis(
            comparisons=comparisons,
            contradictions=contradictions,
            highest_contradiction_severity=max_sev,
            unknown_count=unknown_count,
            consistent_count=consistent_count,
        )
