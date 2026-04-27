"""Tests for the generic scorer."""

from __future__ import annotations

from datetime import date, datetime, timezone

import polars as pl
import pytest

from ccaudit.config import (
    FalsificationConditionConfig,
    PredictionConfig,
    PredictionWindow,
)
from ccaudit.predictions.models import EvidenceBundle, EvidenceSeries
from ccaudit.predictions.scoring import score_prediction


def _evidence(prediction_id: str, **series: pl.DataFrame) -> EvidenceBundle:
    wrapped = {
        n: EvidenceSeries(
            name=n,
            frame=df,
            sources=("synthetic",),
            fetched_at=datetime.now(timezone.utc),
        )
        for n, df in series.items()
    }
    return EvidenceBundle(prediction_id=prediction_id, series=wrapped)


def _p5() -> PredictionConfig:
    return PredictionConfig(
        id="P5_energy",
        tier=1,
        confidence=0.7,
        text="energy realization",
        mechanism="sectoral_a",
        window=PredictionWindow(start=date(2027, 1, 1), end=date(2027, 12, 31)),
        falsification=FalsificationConditionConfig(
            type="composite_or",
            conditions=[
                FalsificationConditionConfig(
                    type="predicate",
                    predicate="regional_load_above",
                    parameters={
                        "region": "dominion",
                        "threshold_gw": 25.0,
                        "kind": "realized",
                    },
                ),
                FalsificationConditionConfig(
                    type="predicate",
                    predicate="regional_load_above",
                    parameters={
                        "region": "ercot",
                        "threshold_gw": 95.0,
                        "kind": "energized_large_load",
                    },
                ),
            ],
        ),
    )


def test_composite_or_one_satisfied_falsifies() -> None:
    pred = _p5()
    evidence = _evidence(
        pred.id,
        **{
            "grid.realized_load.dominion": pl.DataFrame(
                {
                    "date": [date(2027, 6, 1)],
                    "load_gw": [27.0],
                    "_kind": ["realized"],
                }
            ),
            "grid.realized_load.ercot": pl.DataFrame(
                {
                    "date": [date(2027, 6, 1)],
                    "load_gw": [50.0],
                    "_kind": ["energized_large_load"],
                }
            ),
        },
    )
    result = score_prediction(pred, evidence)
    assert result.falsified is True
    assert result.p_falsified_now == 1.0
    assert result.robustness == "robust"


def test_composite_or_neither_satisfied_not_falsified() -> None:
    pred = _p5()
    evidence = _evidence(
        pred.id,
        **{
            "grid.realized_load.dominion": pl.DataFrame(
                {
                    "date": [date(2027, 6, 1)],
                    "load_gw": [12.0],
                    "_kind": ["realized"],
                }
            ),
            "grid.realized_load.ercot": pl.DataFrame(
                {
                    "date": [date(2027, 6, 1)],
                    "load_gw": [50.0],
                    "_kind": ["energized_large_load"],
                }
            ),
        },
    )
    result = score_prediction(pred, evidence)
    assert result.falsified is False


def test_composite_or_all_unscoreable_returns_unscoreable() -> None:
    pred = _p5()
    evidence = _evidence(pred.id)
    result = score_prediction(pred, evidence)
    assert result.robustness == "unscoreable"
    assert result.p_falsified_now == pytest.approx(0.5)


def test_robustness_fragile_under_perturbation_threshold() -> None:
    pred = _p5()
    # Right at the boundary so a 20% perturbation flips the verdict.
    evidence = _evidence(
        pred.id,
        **{
            "grid.realized_load.dominion": pl.DataFrame(
                {
                    "date": [date(2027, 6, 1)],
                    "load_gw": [25.5],
                    "_kind": ["realized"],
                }
            ),
            "grid.realized_load.ercot": pl.DataFrame(
                {
                    "date": [date(2027, 6, 1)],
                    "load_gw": [10.0],
                    "_kind": ["energized_large_load"],
                }
            ),
        },
    )
    strict = score_prediction(pred, evidence, strict=True)
    relaxed = score_prediction(pred, evidence, strict=False, perturbation=0.20)
    assert strict.falsified is True
    assert relaxed.falsified is True
    assert relaxed.robustness == "fragile"
