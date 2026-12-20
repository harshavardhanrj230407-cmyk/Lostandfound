"""Synthetic labelled matching evaluation harness for FindIt.

Contains NO real personal data — all pairs are invented Bengaluru test scenarios.
Reports precision, recall, F1, and false-match rate at the chosen threshold.

Usage:
    python backend/scripts/eval_matching.py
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

SYNTHETIC_PAIRS: list[tuple[bool, dict[str, Any], dict[str, Any]]] = [
    # True matches (5)
    (
        True,
        {
            "id": "l1",
            "user_id": "u1",
            "category": "wallet",
            "title": "Black leather wallet",
            "description": "Black leather bifold wallet lost near Jayanagar 4th Block metro.",
            "brand": "Wildcraft",
            "color": "Black",
            "distinguishing_marks": "Red stitching",
            "lost_at": "2026-12-10T09:00:00+00:00",
            "latitude": 12.9250,
            "longitude": 77.5938,
            "search_radius_km": 10.0,
        },
        {
            "id": "f1",
            "user_id": "u2",
            "category": "wallet",
            "description": "Found black leather wallet near Jayanagar 4th Block complex.",
            "brand": "Wildcraft",
            "color": "Black",
            "distinguishing_marks": "Red stitching",
            "found_at": "2026-12-10T11:30:00+00:00",
            "latitude": 12.9254,
            "longitude": 77.5941,
        },
    ),
    (
        True,
        {
            "id": "l2",
            "user_id": "u1",
            "category": "phone",
            "title": "Blue smartphone",
            "description": "Blue Samsung smartphone with cracked screen guard at Koramangala.",
            "brand": "Samsung",
            "color": "Blue",
            "distinguishing_marks": "Yellow case sticker",
            "lost_at": "2026-12-11T14:00:00+00:00",
            "latitude": 12.9352,
            "longitude": 77.6245,
            "search_radius_km": 10.0,
        },
        {
            "id": "f2",
            "user_id": "u3",
            "category": "phone",
            "description": "Found blue Samsung phone with cracked glass near Koramangala mall.",
            "brand": "Samsung",
            "color": "Blue",
            "distinguishing_marks": "Yellow case sticker",
            "found_at": "2026-12-11T16:00:00+00:00",
            "latitude": 12.9360,
            "longitude": 77.6250,
        },
    ),
    (
        True,
        {
            "id": "l3",
            "user_id": "u1",
            "category": "keys",
            "title": "Silver bike keys",
            "description": "Silver Honda bike keys with black leather strap at Indiranagar metro.",
            "brand": "Honda",
            "color": "Silver",
            "distinguishing_marks": "Brass bell charm",
            "lost_at": "2026-12-12T08:00:00+00:00",
            "latitude": 12.9784,
            "longitude": 77.6408,
            "search_radius_km": 10.0,
        },
        {
            "id": "f3",
            "user_id": "u2",
            "category": "keys",
            "description": "Silver Honda bike keys with black strap found outside Indiranagar metro.",
            "brand": "Honda",
            "color": "Silver",
            "distinguishing_marks": "Brass bell charm",
            "found_at": "2026-12-12T10:00:00+00:00",
            "latitude": 12.9789,
            "longitude": 77.6410,
        },
    ),
    (
        True,
        {
            "id": "l4",
            "user_id": "u1",
            "category": "bag",
            "title": "Grey laptop backpack",
            "description": "Grey Dell laptop backpack left at Majestic bus terminal.",
            "brand": "Dell",
            "color": "Grey",
            "distinguishing_marks": "Small metal pin",
            "lost_at": "2026-12-13T10:00:00+00:00",
            "latitude": 12.9767,
            "longitude": 77.5713,
            "search_radius_km": 10.0,
        },
        {
            "id": "f4",
            "user_id": "u3",
            "category": "bag",
            "description": "Found gray Dell laptop backpack near Majestic bus stand platform.",
            "brand": "Dell",
            "color": "Gray",
            "distinguishing_marks": "Small metal pin",
            "found_at": "2026-12-13T12:00:00+00:00",
            "latitude": 12.9770,
            "longitude": 77.5718,
        },
    ),
    (
        True,
        {
            "id": "l5",
            "user_id": "u1",
            "category": "documents",
            "title": "Metro smart card",
            "description": "Purple metro travel card in clear holder at MG Road.",
            "brand": "Namma Metro",
            "color": "Purple",
            "distinguishing_marks": "Corner notch",
            "lost_at": "2026-12-14T17:00:00+00:00",
            "latitude": 12.9756,
            "longitude": 77.6066,
            "search_radius_km": 10.0,
        },
        {
            "id": "f5",
            "user_id": "u2",
            "category": "documents",
            "description": "Purple metro travel card in clear sleeve found at MG Road station.",
            "brand": "Namma Metro",
            "color": "Purple",
            "distinguishing_marks": "Corner notch",
            "found_at": "2026-12-14T18:30:00+00:00",
            "latitude": 12.9759,
            "longitude": 77.6069,
        },
    ),
    # Non-matches (5)
    (
        False,
        {
            "id": "l6",
            "user_id": "u1",
            "category": "wallet",
            "title": "Brown canvas wallet",
            "description": "Brown fabric wallet lost in Whitefield.",
            "brand": "Skybags",
            "color": "Brown",
            "lost_at": "2026-12-10T09:00:00+00:00",
            "latitude": 12.9698,
            "longitude": 77.7499,
            "search_radius_km": 5.0,
        },
        {
            "id": "f6",
            "user_id": "u2",
            "category": "wallet",
            "description": "Black leather wallet found in Electronic City.",
            "brand": "Tommy",
            "color": "Black",
            "found_at": "2026-12-15T09:00:00+00:00",
            "latitude": 12.8399,
            "longitude": 77.6770,
        },
    ),
    (
        False,
        {
            "id": "l7",
            "user_id": "u1",
            "category": "phone",
            "title": "White Apple iPhone",
            "description": "White iPhone lost at Hebbal flyover.",
            "brand": "Apple",
            "color": "White",
            "lost_at": "2026-12-12T10:00:00+00:00",
            "latitude": 13.0358,
            "longitude": 77.5970,
            "search_radius_km": 10.0,
        },
        {
            "id": "f7",
            "user_id": "u2",
            "category": "bag",
            "description": "White backpack found at Hebbal.",
            "brand": "Nike",
            "color": "White",
            "found_at": "2026-12-12T11:00:00+00:00",
            "latitude": 13.0358,
            "longitude": 77.5970,
        },
    ),
    (
        False,
        {
            "id": "l8",
            "user_id": "u1",
            "category": "keys",
            "title": "Car key fob",
            "description": "Toyota car fob lost in HSR Layout.",
            "brand": "Toyota",
            "color": "Black",
            "lost_at": "2026-12-14T10:00:00+00:00",
            "latitude": 12.9121,
            "longitude": 77.6446,
            "search_radius_km": 10.0,
        },
        {
            "id": "f8",
            "user_id": "u2",
            "category": "keys",
            "description": "Toyota car fob found BEFORE reported loss.",
            "brand": "Toyota",
            "color": "Black",
            "found_at": "2026-12-13T10:00:00+00:00",
            "latitude": 12.9121,
            "longitude": 77.6446,
        },
    ),
    (
        False,
        {
            "id": "l9",
            "user_id": "u1",
            "category": "wallet",
            "title": "Red zip pouch wallet",
            "description": "Red small coin wallet in Malleshwaram.",
            "brand": "Local",
            "color": "Red",
            "lost_at": "2026-12-10T10:00:00+00:00",
            "latitude": 13.0031,
            "longitude": 77.5643,
            "search_radius_km": 10.0,
        },
        {
            "id": "f9",
            "user_id": "u2",
            "category": "wallet",
            "description": "Green leather mens bifold found near Jayanagar.",
            "brand": "Fossil",
            "color": "Green",
            "found_at": "2026-12-19T10:00:00+00:00",
            "latitude": 12.9250,
            "longitude": 77.5938,
        },
    ),
    (
        False,
        {
            "id": "l10",
            "user_id": "u1",
            "category": "bag",
            "title": "Yellow canvas tote",
            "description": "Yellow cotton tote bag lost in Koramangala.",
            "brand": "NoBrand",
            "color": "Yellow",
            "lost_at": "2026-12-10T10:00:00+00:00",
            "latitude": 12.9352,
            "longitude": 77.6245,
            "search_radius_km": 10.0,
        },
        {
            "id": "f10",
            "user_id": "u2",
            "category": "bag",
            "description": "Large black hard-shell rolling suitcase found in Koramangala.",
            "brand": "Samsonite",
            "color": "Black",
            "found_at": "2026-12-18T10:00:00+00:00",
            "latitude": 12.9352,
            "longitude": 77.6245,
        },
    ),
]


def evaluate() -> dict[str, Any]:
    os.environ.setdefault("FINDIT_ENV", "test")
    os.environ.setdefault("FINDIT_DATABASE_URL", "sqlite:///:memory:")
    os.environ.setdefault("FINDIT_ALLOW_EPHEMERAL_DEV_SECRETS", "true")
    os.environ.setdefault("FINDIT_EMBEDDING_BACKEND", "deterministic")

    from app.core.config import build_settings
    from app.core.container import build_container
    from app.services.matching import MatchingEngine, threshold_for_category

    cfg = build_settings()
    container = build_container(cfg)
    engine = MatchingEngine(container)

    tp = fp = tn = fn = 0
    for expected, lost, found in SYNTHETIC_PAIRS:
        l_copy = dict(lost)
        f_copy = dict(found)
        l_copy["text_embedding"] = json.dumps(
            container.embeddings.embed_text(f"{lost['title']} {lost['description']}")
        )
        f_copy["text_embedding"] = json.dumps(container.embeddings.embed_text(found["description"]))
        breakdown = engine.score_pair(l_copy, f_copy)
        thresh = threshold_for_category(lost["category"], cfg.match_threshold)
        predicted = breakdown is not None and breakdown.score_total >= thresh
        if expected and predicted:
            tp += 1
        elif not expected and predicted:
            fp += 1
        elif not expected and not predicted:
            tn += 1
        else:
            fn += 1

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    false_match_rate = fp / (fp + tn) if (fp + tn) else 0.0
    container.db.close()

    return {
        "total_pairs": len(SYNTHETIC_PAIRS),
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "false_match_rate": round(false_match_rate, 4),
    }


def main() -> int:
    metrics = evaluate()
    print(json.dumps(metrics, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
