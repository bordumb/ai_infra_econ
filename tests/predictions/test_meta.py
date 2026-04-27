"""Tests for cross-domain meta-predicates."""

from __future__ import annotations

from datetime import date, datetime, timezone

from ccaudit.predictions.meta import (
    META_REGISTRY,
    energy_realization_above_75pct,
    evaluate_all_meta,
    meta_killshots_active,
)
from ccaudit.predictions.models import ScoringResult


def _r(pid, falsified, robustness="robust"):  # noqa: ANN001
    return ScoringResult(
        prediction_id=pid, falsified=falsified,
        p_falsified_now=1.0 if falsified else 0.0,
        p_falsified_by_window_end=1.0 if falsified else 0.0,
        evidence_used=("e",) if falsified else (),
        robustness=robustness, sub_results=(),
        window_start=date(2026, 4, 1), window_end=date(2027, 4, 1),
        scored_at=datetime.now(timezone.utc),
    )


def test_meta_registry_populated() -> None:
    assert "energy_realization_above_75pct" in META_REGISTRY


def test_energy_realization_killshot_active_when_p5_falsified() -> None:
    out = energy_realization_above_75pct({"P5_energy_realization_gap": _r("P5", True)})
    assert out.truth is True


def test_energy_realization_unscoreable_when_p5_unscoreable() -> None:
    out = energy_realization_above_75pct({"P5_energy_realization_gap": _r("P5", False, "unscoreable")})
    assert out.truth is None


def test_evaluate_all_returns_one_result_per_meta() -> None:
    results = evaluate_all_meta({})
    assert len(results) == len(META_REGISTRY)


def test_meta_killshots_active_returns_bool_map() -> None:
    results = evaluate_all_meta({"P5_energy_realization_gap": _r("P5", True)})
    actives = meta_killshots_active(results)
    assert actives["energy_realization_above_75pct"] is True
