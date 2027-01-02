"""Evaluation harness for the 7-stage MatchMind + RAG Evidence Verification Engine.

Measures precision, recall, F1, contradiction detection accuracy,
evidence-groundedness, and per-pair latency on labelled synthetic test pairs
(explicitly marked as synthetic).
"""

from __future__ import annotations

import json
import os
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.config import build_settings
from app.core.container import build_container
from app.services.matching import MatchingEngine


def run_evaluation() -> dict[str, object]:
    os.environ["FINDIT_ENV"] = "test"
    os.environ["FINDIT_DATABASE_URL"] = "sqlite:///:memory:"
    os.environ["FINDIT_ALLOW_EPHEMERAL_DEV_SECRETS"] = "true"
    os.environ["FINDIT_EMBEDDING_BACKEND"] = "deterministic"
    settings = build_settings()
    container = build_container(settings)
    engine = MatchingEngine(container)
    now = datetime.now(UTC)

    cases = [
        (
            True,
            False,
            {
                "category": "bag",
                "title": "Black backpack",
                "description": "Black backpack with red keychain and laptop compartment near Metro",
                "color": "Black",
                "distinguishing_marks": "Red keychain",
            },
            {
                "category": "bag",
                "description": "Black bag with red keychain and laptop pocket near Metro",
                "color": "Black",
                "distinguishing_marks": "Red keychain",
            },
        ),
        (
            True,
            False,
            {
                "category": "other",
                "title": "Wireless earbuds",
                "description": "White wireless earbuds in charging case near MG Road",
                "color": "White",
                "distinguishing_marks": "Small scratch",
            },
            {
                "category": "other",
                "description": "White bluetooth earphones in charging case near MG Road",
                "color": "White",
                "distinguishing_marks": "Small scratch",
            },
        ),
        (
            False,
            True,
            {
                "category": "phone",
                "title": "Blue mobile phone",
                "description": "Blue smartphone lost near Majestic bus stand",
                "color": "Blue",
                "distinguishing_marks": None,
            },
            {
                "category": "phone",
                "description": "Red mobile phone found near Majestic bus stand",
                "color": "Red",
                "distinguishing_marks": None,
            },
        ),
        (
            False,
            True,
            {
                "category": "wallet",
                "title": "Brown wallet",
                "description": "Brown leather wallet lost in Bengaluru",
                "color": "Brown",
                "distinguishing_marks": None,
                "state": "Karnataka",
            },
            {
                "category": "wallet",
                "description": "Brown leather wallet found in Mumbai",
                "color": "Brown",
                "distinguishing_marks": None,
                "latitude": 19.0760,
                "longitude": 72.8777,
                "state": "Maharashtra",
            },
        ),
        (
            False,
            False,
            {
                "category": "bag",
                "title": "Black backpack",
                "description": "Black backpack",
                "color": None,
                "distinguishing_marks": None,
            },
            {
                "category": "bag",
                "description": "Black backpack",
                "color": None,
                "distinguishing_marks": None,
            },
        ),
    ]

    tp = fp = tn = fn = 0
    contra_ok = grounded_ok = 0
    latencies_ms: list[float] = []

    for idx, (should_match, expect_contra, l_ov, f_ov) in enumerate(cases):
        l_txt = " ".join(str(v) for v in l_ov.values() if v)
        f_txt = " ".join(str(v) for v in f_ov.values() if v)
        lost = {
            "id": f"00000000-0000-0000-0000-0000000001{idx:02d}",
            "user_id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
            "brand": None,
            "size": None,
            "lost_at": (now - timedelta(hours=3)).isoformat(),
            "latitude": 12.9716,
            "longitude": 77.5946,
            "search_radius_km": 10.0,
            "approx_area_name": "Bengaluru",
            "state": "Karnataka",
            "text_embedding": json.dumps(container.embeddings.embed_text(l_txt)),
            "image_embedding": None,
            **l_ov,
        }
        found = {
            "id": f"00000000-0000-0000-0000-0000000002{idx:02d}",
            "user_id": "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
            "brand": None,
            "found_at": (now - timedelta(hours=1)).isoformat(),
            "latitude": 12.9718,
            "longitude": 77.5948,
            "approx_area_name": "Bengaluru",
            "state": "Karnataka",
            "text_embedding": json.dumps(container.embeddings.embed_text(f_txt)),
            "image_embedding": None,
            **f_ov,
        }
        t0 = time.perf_counter()
        res = engine.score_pair(lost, found)
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)

        pred_match = bool(
            res is not None and res.decision_state in {"strong_candidate", "possible_candidate"}
        )
        if pred_match and should_match:
            tp += 1
        elif pred_match and not should_match:
            fp += 1
        elif not pred_match and not should_match:
            tn += 1
        else:
            fn += 1

        has_contra = res is None or (
            res.verification_analysis is not None
            and len(res.verification_analysis.contradictions) > 0
        )
        if has_contra == expect_contra:
            contra_ok += 1
        if res is None or res.validation_passed:
            grounded_ok += 1

    precision = tp / max(1, tp + fp)
    recall = tp / max(1, tp + fn)
    f1 = (2 * precision * recall) / max(1e-9, precision + recall)
    return {
        "dataset_type": "synthetic_smoke_evaluation",
        "total_pairs": len(cases),
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "contradiction_accuracy": round(contra_ok / len(cases), 4),
        "evidence_groundedness": round(grounded_ok / len(cases), 4),
        "avg_latency_ms": round(sum(latencies_ms) / len(latencies_ms), 2),
    }


if __name__ == "__main__":
    print(json.dumps(run_evaluation(), indent=2))
