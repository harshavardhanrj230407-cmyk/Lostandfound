"""Stage 5: Multimodal Similarity & Image-Text Consistency Analysis."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from app.services.embeddings import cosine_similarity


@dataclass(frozen=True)
class MultimodalAnalysis:
    has_lost_image: bool
    has_found_image: bool
    score_image: float
    visual_contradiction: bool
    uncertainty_reason: str | None
    image_text_consistent: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "has_lost_image": self.has_lost_image,
            "has_found_image": self.has_found_image,
            "score_image": round(self.score_image, 4),
            "visual_contradiction": self.visual_contradiction,
            "uncertainty_reason": self.uncertainty_reason,
            "image_text_consistent": self.image_text_consistent,
        }


def _parse_vec(raw: Any) -> list[float] | None:
    if raw is None:
        return None
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, list) and parsed else None
        except ValueError:
            return None
    if isinstance(raw, list) and raw:
        return [float(x) for x in raw]
    return None


class MultimodalVerifier:
    """Evaluates visual similarity and flags incompatible image pairs safely."""

    VISUAL_CONTRADICTION_CUTOFF = 0.25

    @classmethod
    def analyze(cls, lost: dict[str, Any], found: dict[str, Any]) -> MultimodalAnalysis:
        l_vec = _parse_vec(lost.get("image_embedding"))
        f_vec = _parse_vec(found.get("image_embedding"))
        has_l = l_vec is not None
        has_f = f_vec is not None

        if not has_l and not has_f:
            return MultimodalAnalysis(
                has_lost_image=False,
                has_found_image=False,
                score_image=0.0,
                visual_contradiction=False,
                uncertainty_reason="No images uploaded on either report.",
                image_text_consistent=True,
            )

        if not (has_l and has_f):
            return MultimodalAnalysis(
                has_lost_image=has_l,
                has_found_image=has_f,
                score_image=0.0,
                visual_contradiction=False,
                uncertainty_reason="Only one report has an uploaded image; visual comparison uncertain.",
                image_text_consistent=True,
            )

        assert l_vec is not None and f_vec is not None
        sim = max(0.0, min(1.0, cosine_similarity(l_vec, f_vec)))
        visual_conflict = sim < cls.VISUAL_CONTRADICTION_CUTOFF
        return MultimodalAnalysis(
            has_lost_image=True,
            has_found_image=True,
            score_image=sim,
            visual_contradiction=visual_conflict,
            uncertainty_reason=(
                "Uploaded images have very low visual similarity; possible category or appearance mismatch."
                if visual_conflict
                else None
            ),
            image_text_consistent=not visual_conflict,
        )
