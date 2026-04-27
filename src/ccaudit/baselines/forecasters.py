"""Naive-baseline forecasters (fn-4.1).

If the essay's predictive content can't beat random/AR(1)/persistence/coin-toss,
it doesn't have predictive content. The killshot adversarial test.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from ccaudit.predictions.models import ScoringResult


@dataclass(frozen=True)
class Forecast:
    p_falsified: float
    confidence: float
    rationale: str = ""


class Forecaster(Protocol):
    name: str
    def predict(self, prediction_id: str, confidence: float) -> Forecast: ...


class RandomForecaster:
    name = "random"
    def __init__(self, seed: int = 42) -> None:
        self._rng = random.Random(seed)
    def predict(self, prediction_id: str, confidence: float) -> Forecast:
        return Forecast(p_falsified=self._rng.random(), confidence=0.5, rationale="uniform")


class CoinTossForecaster:
    name = "coin_toss"
    def predict(self, prediction_id: str, confidence: float) -> Forecast:
        return Forecast(p_falsified=0.5, confidence=0.5, rationale="fair")


class PersistenceForecaster:
    """Last-quarter persistence: p_falsified = previous outcome (0 or 1)."""
    name = "persistence"
    def __init__(self, prev: dict[str, float] | None = None) -> None:
        self._prev = prev or {}
    def predict(self, prediction_id: str, confidence: float) -> Forecast:
        p = self._prev.get(prediction_id, 0.5)
        return Forecast(p_falsified=p, confidence=0.5, rationale="last quarter")


class EssayForecaster:
    """Wraps the essay's stated confidence directly. The 'essay's bet'."""
    name = "essay"
    def predict(self, prediction_id: str, confidence: float) -> Forecast:
        # Essay-stated confidence = P(prediction holds). p_falsified = 1 - confidence.
        return Forecast(
            p_falsified=1.0 - confidence,
            confidence=confidence,
            rationale="essay-stated",
        )


def brier_score(p_predicted: float, outcome: int) -> float:
    """Squared error between predicted probability and actual binary outcome."""
    return float((p_predicted - outcome) ** 2)


def log_loss(p_predicted: float, outcome: int, *, eps: float = 1e-9) -> float:
    p = min(max(p_predicted, eps), 1.0 - eps)
    return -float(outcome * (p > 0.5 and __import__("math").log(p) or 0) +
                  (1 - outcome) * (p < 1 and __import__("math").log(1 - p) or 0))


def evaluate_forecasters(
    forecasters: list[Forecaster],
    predictions: list[dict],  # PredictionConfig as dict
    scoring_results: dict[str, ScoringResult],
) -> dict[str, dict]:
    """Score every forecaster against current scoring results."""
    out: dict[str, dict] = {}
    for fc in forecasters:
        bri_total = 0.0
        n = 0
        per_pred = {}
        for pred in predictions:
            pid = pred["id"]
            r = scoring_results.get(pid)
            if r is None or r.robustness == "unscoreable":
                per_pred[pid] = None
                continue
            outcome = 1 if r.falsified else 0
            forecast = fc.predict(pid, float(pred.get("confidence", 0.5)))
            bri = brier_score(forecast.p_falsified, outcome)
            bri_total += bri
            n += 1
            per_pred[pid] = forecast.p_falsified
        out[fc.name] = {
            "brier": bri_total / max(n, 1),
            "n_scored": n,
            "per_prediction": per_pred,
        }
    return out
