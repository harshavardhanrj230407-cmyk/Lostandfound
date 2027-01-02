"""Stage 1 (Candidate Retrieval) & Stage 2 (RAG Evidence Retrieval) for MatchMind.

Retrieves private candidate Found Reports using pgvector cosine search (with
SQLite/fallback cosine + lexical synonym retrieval) under strict backend
permission filtering, then builds a provenance-tagged, PII-safe EvidenceContext
for pairwise verification.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from app.core.container import AppContainer
from app.services.embeddings import cosine_similarity, normalize_tokens

ACTIVE_REPORT_STATUSES = ("open", "potential_match", "verification_pending")


@dataclass(frozen=True)
class RetrievalConfig:
    top_k: int = 20
    min_vector_similarity: float = 0.05
    enable_fallback_scan: bool = True
    fallback_limit: int = 50


@dataclass(frozen=True)
class CandidateHit:
    report: dict[str, Any]
    vector_similarity: float
    retrieval_source: str  # "pgvector" | "sqlite_vector" | "metadata_fallback"


@dataclass(frozen=True)
class EvidenceFact:
    source_field: str
    raw_value: str | None
    normalized_tokens: tuple[str, ...] = ()
    status: str = "PRESENT"  # "PRESENT" | "UNKNOWN"


@dataclass
class EvidenceContext:
    lost_report_id: str
    found_report_id: str
    facts: dict[str, EvidenceFact] = field(default_factory=dict)
    image_analysis: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "lost_report_id": self.lost_report_id,
            "found_report_id": self.found_report_id,
            "facts": {
                k: {
                    "source_field": v.source_field,
                    "raw_value": v.raw_value,
                    "status": v.status,
                }
                for k, v in self.facts.items()
            },
            "image_analysis": self.image_analysis,
        }


def _make_fact(source_field: str, raw: Any) -> EvidenceFact:
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return EvidenceFact(source_field=source_field, raw_value=None, status="UNKNOWN")
    raw_str = str(raw).strip()
    return EvidenceFact(
        source_field=source_field,
        raw_value=raw_str,
        normalized_tokens=tuple(normalize_tokens(raw_str)),
        status="PRESENT",
    )


class CandidateRetriever:
    """Stage 1: Private candidate retrieval with pgvector + metadata/synonym fallback."""

    def __init__(self, container: AppContainer, config: RetrievalConfig | None = None) -> None:
        self._c = container
        self.config = config or RetrievalConfig()

    def retrieve_found_candidates(
        self,
        lost_report: dict[str, Any],
        *,
        actor_role: str = "system_matcher",
    ) -> list[CandidateHit]:
        """Retrieve private Found Reports eligible for comparison against `lost_report`.

        Pre-filters by category, active status, non-merged, and excludes the same user.
        Never exposes an unrestricted public vector index.
        """
        if actor_role not in {"system_matcher", "admin", "superadmin", "moderator"}:
            raise PermissionError("Unauthorised caller for private candidate retrieval.")

        lost_vec = (
            json.loads(lost_report["text_embedding"])
            if isinstance(lost_report.get("text_embedding"), str)
            else lost_report.get("text_embedding")
        )
        hits_by_id: dict[str, CandidateHit] = {}

        if self._c.db.is_postgres and isinstance(lost_vec, list) and len(lost_vec) > 0:
            vec_literal = "[" + ",".join(f"{float(x):.6f}" for x in lost_vec) + "]"
            pg_rows = self._c.db.fetchall(
                """
                SELECT *, (1.0 - (text_embedding <=> ?::vector)) AS vec_sim
                FROM found_reports
                WHERE category = ?
                  AND status IN (?, ?, ?)
                  AND merged_into_id IS NULL
                  AND user_id != ?
                  AND text_embedding IS NOT NULL
                ORDER BY text_embedding <=> ?::vector ASC
                LIMIT ?
                """,
                (
                    vec_literal,
                    lost_report["category"],
                    *ACTIVE_REPORT_STATUSES,
                    lost_report["user_id"],
                    vec_literal,
                    self.config.top_k,
                ),
            )
            for r in pg_rows:
                sim = max(0.0, float(r.get("vec_sim") or 0.0))
                if sim >= self.config.min_vector_similarity:
                    hits_by_id[r["id"]] = CandidateHit(
                        report=r, vector_similarity=round(sim, 4), retrieval_source="pgvector"
                    )

        if self.config.enable_fallback_scan and len(hits_by_id) < self.config.top_k:
            rows = self._c.db.fetchall(
                """
                SELECT * FROM found_reports
                WHERE category = ?
                  AND status IN (?, ?, ?)
                  AND merged_into_id IS NULL
                  AND user_id != ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (
                    lost_report["category"],
                    *ACTIVE_REPORT_STATUSES,
                    lost_report["user_id"],
                    self.config.fallback_limit,
                ),
            )
            scored_fallback: list[CandidateHit] = []
            for r in rows:
                if r["id"] in hits_by_id:
                    continue
                found_vec = (
                    json.loads(r["text_embedding"])
                    if isinstance(r.get("text_embedding"), str)
                    else r.get("text_embedding")
                )
                if (
                    isinstance(lost_vec, list)
                    and isinstance(found_vec, list)
                    and lost_vec
                    and found_vec
                ):
                    sim = max(0.0, cosine_similarity(lost_vec, found_vec))
                    src = "sqlite_vector" if not self._c.db.is_postgres else "metadata_fallback"
                else:
                    sim = 0.0
                    src = "metadata_fallback"
                scored_fallback.append(
                    CandidateHit(report=r, vector_similarity=round(sim, 4), retrieval_source=src)
                )
            scored_fallback.sort(key=lambda h: h.vector_similarity, reverse=True)
            for h in scored_fallback:
                if len(hits_by_id) >= self.config.top_k:
                    break
                hits_by_id[h.report["id"]] = h

        ordered = list(hits_by_id.values())
        ordered.sort(key=lambda h: h.vector_similarity, reverse=True)
        return ordered[: self.config.top_k]


class EvidenceContextBuilder:
    """Stage 2: Builds a provenance-tagged, PII-safe RAG EvidenceContext for a pair."""

    @staticmethod
    def build(
        lost: dict[str, Any],
        found: dict[str, Any],
        *,
        image_analysis: dict[str, Any] | None = None,
    ) -> EvidenceContext:
        facts: dict[str, EvidenceFact] = {
            "lost_report.category": _make_fact("lost_report.category", lost.get("category")),
            "found_report.category": _make_fact("found_report.category", found.get("category")),
            "lost_report.title": _make_fact("lost_report.title", lost.get("title")),
            "lost_report.description": _make_fact(
                "lost_report.description", lost.get("description")
            ),
            "found_report.description": _make_fact(
                "found_report.description", found.get("description")
            ),
            "lost_report.brand": _make_fact("lost_report.brand", lost.get("brand")),
            "found_report.brand": _make_fact("found_report.brand", found.get("brand")),
            "lost_report.color": _make_fact("lost_report.color", lost.get("color")),
            "found_report.color": _make_fact("found_report.color", found.get("color")),
            "lost_report.size": _make_fact("lost_report.size", lost.get("size")),
            "lost_report.distinguishing_marks": _make_fact(
                "lost_report.distinguishing_marks", lost.get("distinguishing_marks")
            ),
            "found_report.distinguishing_marks": _make_fact(
                "found_report.distinguishing_marks", found.get("distinguishing_marks")
            ),
            "lost_report.lost_at": _make_fact("lost_report.lost_at", lost.get("lost_at")),
            "found_report.found_at": _make_fact("found_report.found_at", found.get("found_at")),
            "lost_report.state": _make_fact("lost_report.state", lost.get("state")),
            "found_report.state": _make_fact("found_report.state", found.get("state")),
            "lost_report.district": _make_fact("lost_report.district", lost.get("district")),
            "found_report.district": _make_fact("found_report.district", found.get("district")),
            "lost_report.city": _make_fact(
                "lost_report.city", lost.get("city_town") or lost.get("city")
            ),
            "found_report.city": _make_fact(
                "found_report.city", found.get("city_town") or found.get("city")
            ),
            "lost_report.location": _make_fact(
                "lost_report.location", lost.get("approx_area_name")
            ),
            "found_report.location": _make_fact(
                "found_report.location", found.get("approx_area_name")
            ),
            "lost_report.landmark": _make_fact("lost_report.landmark", lost.get("landmark")),
            "found_report.landmark": _make_fact("found_report.landmark", found.get("landmark")),
            "found_report.item_condition": _make_fact(
                "found_report.item_condition", found.get("item_condition")
            ),
        }
        return EvidenceContext(
            lost_report_id=str(lost["id"]),
            found_report_id=str(found["id"]),
            facts=facts,
            image_analysis=image_analysis or {},
        )
