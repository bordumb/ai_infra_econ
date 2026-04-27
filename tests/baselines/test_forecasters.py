"""Tests for baseline forecasters."""

from __future__ import annotations

from datetime import date, datetime, timezone

from ccaudit.baselines.forecasters import (
    CoinTossForecaster,
    EssayForecaster,
    PersistenceForecaster,
    RandomForecaster,
    brier_score,
    evaluate_forecasters,
)
from ccaudit.predictions.models import ScoringResult


def _r(pid, falsified):  # noqa: ANN001
    return ScoringResult(
        prediction_id=pid, falsified=falsified,
        p_falsified_now=1.0 if falsified else 0.0,
        p_falsified_by_window_end=1.0 if falsified else 0.0,
        evidence_used=(), robustness="robust", sub_results=(),
        window_start=date(2026, 4, 1), window_end=date(2027, 4, 1),
        scored_at=datetime.now(timezone.utc),
    )


def test_brier_score() -> None:
    assert brier_score(1.0, 1) == 0.0
    assert brier_score(0.0, 1) == 1.0
    assert abs(brier_score(0.5, 0) - 0.25) < 1e-9


def test_evaluate_forecasters_returns_per_forecaster_brier() -> None:
    preds = [{"id": "P1", "confidence": 0.6}, {"id": "P2", "confidence": 0.7}]
    results = {"P1": _r("P1", False), "P2": _r("P2", True)}
    forecasters = [EssayForecaster(), CoinTossForecaster(), RandomForecaster(seed=1)]
    out = evaluate_forecasters(forecasters, preds, results)
    assert "essay" in out and "coin_toss" in out and "random" in out
    assert out["essay"]["n_scored"] == 2


def test_essay_forecaster_uses_stated_confidence() -> None:
    f = EssayForecaster()
    forecast = f.predict("P1", 0.7)
    assert abs(forecast.p_falsified - 0.3) < 1e-9


def test_persistence_uses_prev_outcomes() -> None:
    f = PersistenceForecaster(prev={"P1": 1.0})
    forecast = f.predict("P1", 0.6)
    assert forecast.p_falsified == 1.0
