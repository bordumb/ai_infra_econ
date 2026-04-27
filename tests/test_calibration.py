"""Tests for calibration tracking."""

from __future__ import annotations

from datetime import date, datetime, timezone

from ccaudit.calibration import evaluate_calibration, render_calibration_report
from ccaudit.predictions.models import ScoringResult


def _r(pid, falsified, robustness="robust"):  # noqa: ANN001
    return ScoringResult(
        prediction_id=pid, falsified=falsified,
        p_falsified_now=1.0 if falsified else 0.0,
        p_falsified_by_window_end=1.0 if falsified else 0.0,
        evidence_used=(), robustness=robustness, sub_results=(),
        window_start=date(2026, 4, 1), window_end=date(2027, 4, 1),
        scored_at=datetime.now(timezone.utc),
    )


def test_brier_zero_when_essay_perfect() -> None:
    preds = [{"id": "P1", "confidence": 1.0}, {"id": "P2", "confidence": 1.0}]
    results = {"P1": _r("P1", False), "P2": _r("P2", False)}
    rep = evaluate_calibration(preds, results)
    assert rep.essay_brier == 0.0
    assert rep.n_predictions_scored == 2


def test_brier_one_when_essay_completely_wrong() -> None:
    preds = [{"id": "P1", "confidence": 1.0}]
    results = {"P1": _r("P1", True)}
    rep = evaluate_calibration(preds, results)
    assert rep.essay_brier == 1.0


def test_unscoreable_predictions_excluded() -> None:
    preds = [{"id": "P1", "confidence": 0.6}]
    results = {"P1": _r("P1", False, robustness="unscoreable")}
    rep = evaluate_calibration(preds, results)
    assert rep.n_predictions_scored == 0


def test_render_calibration_insufficient_data() -> None:
    preds = [{"id": "P1", "confidence": 0.6}]
    results = {"P1": _r("P1", False)}
    rep = evaluate_calibration(preds, results)
    rendered = render_calibration_report(rep)
    assert "insufficient data" in rendered
