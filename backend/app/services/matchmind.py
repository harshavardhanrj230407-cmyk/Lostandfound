"""MatchMind custom local text & feature ranker (pure Python, JSON artifacts only).

Uses a reproducible logistic regression ranker over privacy-safe numeric match
features (`text`, `location`, `time`, `attributes`, `lexical_jaccard`) so it runs
offline with zero external API calls, zero pickle deserialization risks, and
small memory footprint. MatchMind outputs remain advisory leads for human review
only — never final ownership decisions.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

FEATURE_NAMES: tuple[str, ...] = (
    "score_text",
    "score_location",
    "score_time",
    "score_attributes",
    "lexical_jaccard",
)

DEFAULT_MODEL_PATH = Path(__file__).resolve().parent / "matchmind_model_v1.json"


def _sigmoid(z: float) -> float:
    clamped = max(-35.0, min(35.0, z))
    return 1.0 / (1.0 + math.exp(-clamped))


@dataclass(frozen=True)
class MatchMindModel:
    version: str
    weights: list[float]
    bias: float
    threshold: float = 0.55
    backend: str = "local_logistic_v1"
    metrics: dict[str, Any] | None = None
    dataset_size: int = 0

    def predict_proba(self, features: list[float]) -> float:
        if len(features) != len(self.weights):
            raise ValueError(f"Expected {len(self.weights)} features, got {len(features)}.")
        z = self.bias + sum(w * x for w, x in zip(self.weights, features, strict=True))
        return _sigmoid(z)

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "backend": self.backend,
            "feature_names": list(FEATURE_NAMES),
            "weights": [round(w, 6) for w in self.weights],
            "bias": round(self.bias, 6),
            "threshold": round(self.threshold, 4),
            "dataset_size": self.dataset_size,
            "metrics": self.metrics or {},
        }

    def save_json(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")

    @classmethod
    def load_json(cls, path: Path) -> MatchMindModel:
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(
            version=str(data["version"]),
            weights=[float(w) for w in data["weights"]],
            bias=float(data["bias"]),
            threshold=float(data.get("threshold", 0.55)),
            backend=str(data.get("backend", "local_logistic_v1")),
            metrics=dict(data.get("metrics", {})),
            dataset_size=int(data.get("dataset_size", 0)),
        )


def compute_binary_metrics(
    model: MatchMindModel,
    samples: list[tuple[list[float], int]],
    threshold: float | None = None,
) -> dict[str, float | int]:
    """Compute honest precision, recall, accuracy, and false-match rate."""
    cutoff = model.threshold if threshold is None else threshold
    tp = fp = tn = fn = 0
    for feats, label in samples:
        pred = 1 if model.predict_proba(feats) >= cutoff else 0
        if pred == 1 and label == 1:
            tp += 1
        elif pred == 1 and label == 0:
            fp += 1
        elif pred == 0 and label == 0:
            tn += 1
        else:
            fn += 1
    total = max(1, tp + fp + tn + fn)
    precision = tp / max(1, tp + fp)
    recall = tp / max(1, tp + fn)
    fmr = fp / max(1, fp + tn)
    acc = (tp + tn) / total
    return {
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "false_match_rate": round(fmr, 4),
        "accuracy": round(acc, 4),
    }


def train_logistic_ranker(
    train_samples: list[tuple[list[float], int]],
    *,
    version: str = "matchmind-logistic-v1",
    epochs: int = 600,
    lr: float = 0.8,
    l2: float = 0.005,
    threshold: float = 0.55,
) -> MatchMindModel:
    """Train a deterministic L2-regularised logistic regression ranker using gradient descent."""
    if not train_samples:
        raise ValueError("train_samples cannot be empty.")
    n_features = len(train_samples[0][0])
    weights = [0.0] * n_features
    bias = 0.0
    n = float(len(train_samples))

    for _ in range(epochs):
        grad_w = [0.0] * n_features
        grad_b = 0.0
        for feats, label in train_samples:
            z = bias + sum(w * x for w, x in zip(weights, feats, strict=True))
            err = _sigmoid(z) - float(label)
            for i in range(n_features):
                grad_w[i] += err * feats[i]
            grad_b += err
        for i in range(n_features):
            weights[i] -= lr * ((grad_w[i] / n) + l2 * weights[i])
        bias -= lr * (grad_b / n)

    base = MatchMindModel(
        version=version,
        weights=weights,
        bias=bias,
        threshold=threshold,
        dataset_size=len(train_samples),
    )
    train_metrics = compute_binary_metrics(base, train_samples, threshold=threshold)
    return MatchMindModel(
        version=version,
        weights=weights,
        bias=bias,
        threshold=threshold,
        dataset_size=len(train_samples),
        metrics={"train": train_metrics},
    )


def load_active_model(path: Path = DEFAULT_MODEL_PATH) -> MatchMindModel | None:
    if path.exists():
        try:
            return MatchMindModel.load_json(path)
        except (OSError, ValueError, KeyError, json.JSONDecodeError):
            return None
    return None
