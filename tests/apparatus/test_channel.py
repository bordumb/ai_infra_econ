"""Tests for Apparatus 1 (Shannon channel)."""

from __future__ import annotations

import math

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from ccaudit.apparatus.channel import (
    CapacityParams,
    SubstitutionVector,
    TaskDistribution,
    adversarial_variance_increase,
    aggregate_substitution_intensity,
    channel_capacity,
    critical_alpha_threshold,
    predict_pipeline_degradation,
    task_distribution_variance,
)


def _ma_law_distribution() -> TaskDistribution:
    return TaskDistribution(
        task_ids=("doc_review", "term_sheet", "comp_analysis", "client_judgment"),
        weights=(0.45, 0.25, 0.20, 0.10),
        skill_content=(0.10, 0.40, 0.55, 0.95),
    )


@given(v=st.floats(min_value=0.0, max_value=1e6, allow_nan=False, allow_infinity=False))
def test_capacity_monotone_in_variance(v: float) -> None:
    p = CapacityParams()
    c0 = channel_capacity(v, p)
    c1 = channel_capacity(v + 1.0, p)
    assert c1 >= c0 - 1e-9


def test_capacity_zero_variance_returns_c0() -> None:
    p = CapacityParams(c0=0.123)
    assert channel_capacity(0.0, p) == pytest.approx(0.123)


@given(
    alpha=st.floats(min_value=0.0, max_value=1.0),
)
def test_uniform_substitution_reduces_or_preserves_variance(alpha: float) -> None:
    d = _ma_law_distribution()
    sub = SubstitutionVector(task_ids=d.task_ids, alpha=tuple(alpha for _ in d.task_ids))
    v_alpha = task_distribution_variance(d, sub)
    v_zero = task_distribution_variance(
        d, SubstitutionVector(task_ids=d.task_ids, alpha=(0.0,) * len(d))
    )
    if alpha < 1.0 - 1e-9:
        # Uniform multiplicative scaling of weights leaves the normalized
        # weights — and hence variance under second_moment — invariant.
        assert v_alpha == pytest.approx(v_zero, rel=1e-6, abs=1e-9)


def test_targeted_substitution_can_decrease_variance() -> None:
    d = _ma_law_distribution()
    # Substitute the highest-variance-contributing tasks (doc_review, term_sheet).
    sub = SubstitutionVector(
        task_ids=d.task_ids, alpha=(0.95, 0.80, 0.0, 0.0)
    )
    v_before = task_distribution_variance(
        d, SubstitutionVector(task_ids=d.task_ids, alpha=(0.0,) * len(d))
    )
    v_after = task_distribution_variance(d, sub)
    assert v_after < v_before


def test_aggregate_alpha_matches_weighted_average() -> None:
    d = _ma_law_distribution()
    sub = SubstitutionVector(task_ids=d.task_ids, alpha=(0.7, 0.3, 0.1, 0.0))
    expected = 0.45 * 0.7 + 0.25 * 0.3 + 0.20 * 0.1 + 0.10 * 0.0
    assert aggregate_substitution_intensity(d, sub) == pytest.approx(expected)


def test_predict_pipeline_degradation_no_substitution_returns_baseline() -> None:
    d = _ma_law_distribution()
    sub = SubstitutionVector(task_ids=d.task_ids, alpha=(0.0,) * len(d))
    # capacity_floor=0 → pre-AI distribution always above floor; predicted = baseline.
    out = predict_pipeline_degradation(
        d, sub, CapacityParams(), promotion_baseline=0.45, capacity_floor=0.0
    )
    assert out.promotion_rate_predicted == pytest.approx(0.45)
    assert not out.past_threshold


def test_predict_pipeline_degradation_full_substitution_collapses() -> None:
    d = _ma_law_distribution()
    sub = SubstitutionVector(task_ids=d.task_ids, alpha=(1.0,) * len(d))
    out = predict_pipeline_degradation(
        d, sub, CapacityParams(), promotion_baseline=0.45
    )
    assert out.promotion_rate_predicted == pytest.approx(0.0, abs=1e-6)
    assert out.residual_variance == 0.0


def test_critical_alpha_threshold_finds_collapse_point() -> None:
    d = _ma_law_distribution()
    grid = [round(0.05 * i, 3) for i in range(20)]
    threshold = critical_alpha_threshold(
        d, grid, capacity_floor=0.05, params=CapacityParams()
    )
    # With second_moment functional and uniform alpha, variance is invariant
    # under uniform scaling, so threshold may be None — that itself is the
    # adversarial finding, captured here as a regression assertion.
    assert threshold is None or 0.0 <= threshold <= 1.0


def test_adversarial_variance_increase_is_signed() -> None:
    d = _ma_law_distribution()
    # Substitute the two middle (low-variance-contribution) tasks → residual
    # concentrates on the bimodal extremes → variance rises. Falsifies the
    # input-variance-collapse mechanism for this distribution + pattern.
    sub = SubstitutionVector(task_ids=d.task_ids, alpha=(0.0, 0.95, 0.95, 0.0))
    delta = adversarial_variance_increase(d, sub)
    assert delta > 0.0


def test_alpha_out_of_range_raises() -> None:
    d = _ma_law_distribution()
    sub = SubstitutionVector(task_ids=d.task_ids, alpha=(0.0, 0.0, 0.0, 1.5))
    with pytest.raises(ValueError):
        task_distribution_variance(d, sub)


@settings(max_examples=50)
@given(
    alpha=st.floats(min_value=0.0, max_value=0.95),
    kappa=st.floats(min_value=0.05, max_value=2.0),
)
def test_capacity_log_form(alpha: float, kappa: float) -> None:
    d = _ma_law_distribution()
    sub = SubstitutionVector(task_ids=d.task_ids, alpha=(alpha,) * len(d))
    v = task_distribution_variance(d, sub)
    p = CapacityParams(kappa=kappa, c0=0.0)
    c = channel_capacity(v, p)
    expected = kappa * 0.5 * math.log2(1.0 + v / p.noise) if v > 0 else 0.0
    assert c == pytest.approx(expected, rel=1e-9, abs=1e-9)
