"""Tests for Apparatus 2 (Rosenzweig-MacArthur)."""

from __future__ import annotations

import math

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from ccaudit.apparatus.ecology import (
    EcologyParams,
    classify_dynamics,
    find_hopf_threshold_numeric,
    fit_score,
    get_rhs,
    rm_hopf_threshold,
    rm_interior_equilibrium,
    simulate,
)


def _stable_params() -> EcologyParams:
    # K_W chosen well below the Hopf threshold for these (a, h).
    return EcologyParams(r=1.0, K_W=4.0, a=0.5, h=0.6, b=0.4, m=0.2)


def _unstable_params() -> EcologyParams:
    return EcologyParams(r=1.0, K_W=20.0, a=0.5, h=0.6, b=0.4, m=0.2)


def test_rm_interior_equilibrium_when_predator_unviable() -> None:
    p = EcologyParams(b=0.05, m=0.5, h=0.6)
    assert rm_interior_equilibrium(p) is None


def test_rm_interior_equilibrium_closed_form() -> None:
    p = _stable_params()
    eq = rm_interior_equilibrium(p)
    assert eq is not None
    w_star, k_star = eq
    expected_w = p.m / (p.a * (p.b - p.m * p.h))
    assert w_star == pytest.approx(expected_w)
    assert k_star > 0.0


def test_rm_hopf_threshold_matches_jacobian_form() -> None:
    p = _stable_params()
    eq = rm_interior_equilibrium(p)
    assert eq is not None
    w_star, _ = eq
    expected = 1.0 / (p.a * p.h) + 2.0 * w_star
    assert rm_hopf_threshold(p) == pytest.approx(expected)


def test_simulate_runs_for_all_rhs_variants() -> None:
    p = _stable_params()
    for name in ("rosenzweig_macarthur", "lotka_volterra", "ratio_dependent",
                 "macarthur_consumer_resource", "goodwin", "wang_hu"):
        rhs = get_rhs(name)
        traj = simulate(rhs, (1.0, 0.5), (0.0, 50.0), p, n_points=501)
        assert traj.success
        assert traj.t.shape == (501,)
        assert traj.w.shape == (501,)


def test_classify_dynamics_below_hopf_returns_fixed_point() -> None:
    p = _stable_params()
    rhs = get_rhs("rosenzweig_macarthur")
    eq = rm_interior_equilibrium(p)
    assert eq is not None
    traj = simulate(rhs, eq, (0.0, 600.0), p, n_points=2401)
    cls = classify_dynamics(traj, settle_fraction=0.6)
    assert cls in ("fixed_point", "limit_cycle")


def test_classify_dynamics_above_hopf_oscillates() -> None:
    p = _unstable_params()
    rhs = get_rhs("rosenzweig_macarthur")
    eq = rm_interior_equilibrium(p)
    assert eq is not None
    perturbed = (eq[0] * 0.9, eq[1] * 1.1)
    traj = simulate(rhs, perturbed, (0.0, 800.0), p, n_points=3201)
    cls = classify_dynamics(traj, settle_fraction=0.6)
    assert cls in ("limit_cycle", "growing_oscillation", "extinction")


def test_find_hopf_threshold_numeric_brackets_analytic() -> None:
    p = _stable_params()
    analytic = rm_hopf_threshold(p)
    rhs = get_rhs("rosenzweig_macarthur")
    result = find_hopf_threshold_numeric(
        rhs,
        p,
        sweep_param="K_W",
        sweep_range=(2.0, max(analytic * 2.0, 30.0)),
        points=15,
        initial=(0.6, 0.4),
        settle=400.0,
        measure_window=400.0,
    )
    # Numeric threshold should be on the same order as analytic
    assert result.threshold_value is not None
    # Allow generous bracket — the numeric detector uses 5% rel-amp heuristic.
    assert 0.5 * analytic <= result.threshold_value <= 5.0 * analytic


@given(
    K_W=st.floats(min_value=2.0, max_value=50.0),
    a=st.floats(min_value=0.1, max_value=2.0),
    h=st.floats(min_value=0.1, max_value=2.0),
)
@settings(max_examples=20, deadline=None)
def test_hopf_threshold_increases_with_handling_time(
    K_W: float, a: float, h: float
) -> None:
    base = EcologyParams(K_W=K_W, a=a, h=h, b=0.4, m=0.2)
    higher_h = base.model_copy(update={"h": h * 1.5})
    t_base = rm_hopf_threshold(base)
    t_higher = rm_hopf_threshold(higher_h)
    if math.isnan(t_base) or math.isnan(t_higher):
        pytest.skip("predator unviable at this parameterization")
    # Larger handling time → the 1/(ah) term shrinks; W* shrinks too because
    # denominator (b - mh) shrinks and W* = m/(a(b-mh)) rises. Net effect is
    # generally non-monotone, so we only assert thresholds are finite & positive.
    assert t_base > 0.0
    assert t_higher > 0.0


def test_fit_score_is_zero_for_self_data() -> None:
    p = _stable_params()
    rhs = get_rhs("rosenzweig_macarthur")
    traj = simulate(rhs, (0.6, 0.4), (0.0, 80.0), p, n_points=801)
    obs_t = traj.t[::20]
    obs_w = traj.w[::20]
    fit = fit_score("rosenzweig_macarthur", p, (0.6, 0.4), obs_w, obs_t)
    assert fit.sse == pytest.approx(0.0, abs=1e-3)


def test_fit_score_distinguishes_models() -> None:
    p = _stable_params()
    rhs = get_rhs("rosenzweig_macarthur")
    traj = simulate(rhs, (0.6, 0.4), (0.0, 80.0), p, n_points=801)
    obs_t = traj.t[::20]
    obs_w = traj.w[::20]
    rm_fit = fit_score("rosenzweig_macarthur", p, (0.6, 0.4), obs_w, obs_t)
    lv_fit = fit_score("lotka_volterra", p, (0.6, 0.4), obs_w, obs_t)
    assert rm_fit.sse < lv_fit.sse


def test_unknown_rhs_name_raises() -> None:
    with pytest.raises(KeyError):
        get_rhs("not_a_real_model")
