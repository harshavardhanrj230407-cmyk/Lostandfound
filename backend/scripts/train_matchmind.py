"""Train and evaluate the local MatchMind logistic ranker on the synthetic 120-pair dataset.

Uses a deterministic 70/30 train/test split and writes a safe JSON artifact
(`backend/app/services/matchmind_model_v1.json`) with honest held-out metrics.
No real personal data is used.

Usage:
    python backend/scripts/train_matchmind.py
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from scripts.eval_matching import build_synthetic_pairs  # noqa: E402


def _extract_features(
    engine: Any, lost: dict[str, Any], found: dict[str, Any]
) -> list[float] | None:
    from app.services.embeddings import normalize_tokens

    breakdown = engine.score_pair(lost, found)
    if breakdown is None:
        return None
    lost_tok = set(
        normalize_tokens(
            " ".join(
                str(lost.get(k) or "")
                for k in ("title", "description", "brand", "color", "distinguishing_marks")
            )
        )
    )
    found_tok = set(
        normalize_tokens(
            " ".join(
                str(found.get(k) or "")
                for k in ("description", "brand", "color", "distinguishing_marks")
            )
        )
    )
    jaccard = len(lost_tok & found_tok) / max(1, len(lost_tok | found_tok))
    return [
        breakdown.score_text,
        breakdown.score_location,
        breakdown.score_time,
        breakdown.score_attributes,
        round(jaccard, 4),
    ]


def main() -> None:
    os.environ.setdefault("FINDIT_ENV", "development")
    os.environ.setdefault("FINDIT_DATABASE_URL", "sqlite:///:memory:")
    os.environ.setdefault("FINDIT_ALLOW_EPHEMERAL_DEV_SECRETS", "true")
    os.environ.setdefault("FINDIT_EMBEDDING_BACKEND", "deterministic")
    os.environ.setdefault("FINDIT_LLM_PROVIDER", "none")

    from app.core.config import get_settings
    from app.core.container import build_container
    from app.services.matching import MatchingEngine
    from app.services.matchmind import (
        DEFAULT_MODEL_PATH,
        MatchMindModel,
        compute_binary_metrics,
        train_logistic_ranker,
    )

    container = build_container(get_settings())
    engine = MatchingEngine(container)
    pairs = build_synthetic_pairs()

    samples: list[tuple[list[float], int]] = []
    for is_match, _kind, lost, found in pairs:
        lost_emb = container.embeddings.embed_text(
            " ".join(
                str(lost.get(k) or "")
                for k in ("title", "description", "brand", "color", "distinguishing_marks")
            )
        )
        found_emb = container.embeddings.embed_text(
            " ".join(
                str(found.get(k) or "")
                for k in ("description", "brand", "color", "distinguishing_marks")
            )
        )
        lost_copy = {**lost, "text_embedding": json.dumps(lost_emb)}
        found_copy = {**found, "text_embedding": json.dumps(found_emb)}
        feats = _extract_features(engine, lost_copy, found_copy)
        if feats is not None:
            samples.append((feats, 1 if is_match else 0))

    # Deterministic stratified split: every 3rd sample -> held-out test set
    train_set = [s for idx, s in enumerate(samples) if idx % 3 != 0]
    test_set = [s for idx, s in enumerate(samples) if idx % 3 == 0]

    trained = train_logistic_ranker(
        train_set,
        version="matchmind-logistic-v1",
        epochs=600,
        lr=0.8,
        l2=0.005,
        threshold=0.55,
    )
    test_metrics = compute_binary_metrics(trained, test_set, threshold=trained.threshold)
    final_model = MatchMindModel(
        version=trained.version,
        weights=trained.weights,
        bias=trained.bias,
        threshold=trained.threshold,
        backend=trained.backend,
        dataset_size=len(samples),
        metrics={
            "dataset_note": "Synthetic 120-pair Bengaluru dataset (not real user data).",
            "train_count": len(train_set),
            "test_count": len(test_set),
            "train": (trained.metrics or {}).get("train", {}),
            "test": test_metrics,
        },
    )
    final_model.save_json(DEFAULT_MODEL_PATH)
    print(json.dumps(final_model.to_dict(), indent=2))


if __name__ == "__main__":
    main()
