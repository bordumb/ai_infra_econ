"""Tests for Apparatus 3 (coupling)."""

from __future__ import annotations

import numpy as np
import pytest

from ccaudit.apparatus import channel as ch
from ccaudit.apparatus import ecology as ec
from ccaudit.apparatus.coupling import (
    CouplingParams,
    coupling_is_qualitative,
    simulate_coupled,
)


def _dist() -> ch.TaskDistribution:
    return ch.TaskDistribution(
        task_ids=("a", "b", "c", "d"),
        weights=(0.4, 0.3, 0.2, 0.1),
        skill_content=(0.1, 0.4, 0.6, 0.95),
    )


def test_coupled_simulation_runs() -> None:
    traj = simulate_coupled(
        initial=(2.0, 0.4, 0.1),
        t_span=(0.0, 80.0),
        base_eco=ec.EcologyParams(K_W=6.0, a=0.5, h=0.6, b=0.4, m=0.2, r=1.0),
        base_capacity=ch.CapacityParams(),
        coupling=CouplingParams(),
        distribution=_dist(),
        promotion_baseline=0.45,
        n_points=801,
    )
    assert traj.success
    assert traj.alpha.min() >= 0.0
    assert traj.alpha.max() <= 1.0


def test_coupling_is_qualitative_when_strong_coupling() -> None:
    base_eco = ec.EcologyParams(K_W=6.0, a=0.5, h=0.6, b=0.4, m=0.2, r=1.0)
    cap = ch.CapacityParams()
    dist = _dist()

    rhs = ec.get_rhs("rosenzweig_macarthur")
    uncoupled = ec.simulate(rhs, (2.0, 0.4), (0.0, 80.0), base_eco, n_points=801)

    strong_coupling = CouplingParams(sigma_to_alpha=1.5, alpha_to_sigma=1.5)
    coupled = simulate_coupled(
        initial=(2.0, 0.4, 0.5),
        t_span=(0.0, 80.0),
        base_eco=base_eco,
        base_capacity=cap,
        coupling=strong_coupling,
        distribution=dist,
        promotion_baseline=0.45,
        n_points=801,
    )
    assert coupling_is_qualitative(coupled, uncoupled.w, uncoupled.k)


def test_coupling_is_minimal_when_zero_coupling() -> None:
    base_eco = ec.EcologyParams(K_W=6.0, a=0.5, h=0.6, b=0.4, m=0.2, r=1.0)
    cap = ch.CapacityParams()
    dist = _dist()

    rhs = ec.get_rhs("rosenzweig_macarthur")
    uncoupled = ec.simulate(rhs, (2.0, 0.4), (0.0, 80.0), base_eco, n_points=801)

    zero_coupling = CouplingParams(sigma_to_alpha=0.0, alpha_to_sigma=0.0)
    coupled = simulate_coupled(
        initial=(2.0, 0.4, 0.0),
        t_span=(0.0, 80.0),
        base_eco=base_eco,
        base_capacity=cap,
        coupling=zero_coupling,
        distribution=dist,
        promotion_baseline=0.45,
        n_points=801,
    )
    # alpha=0 and zero coupling → channel scaling = 1 → identical to uncoupled.
    assert coupled.w == pytest.approx(uncoupled.w, rel=1e-3, abs=1e-3)
    assert not coupling_is_qualitative(coupled, uncoupled.w, uncoupled.k)


def test_coupled_alpha_grows_under_high_capital_pressure() -> None:
    base_eco = ec.EcologyParams(K_W=6.0, a=0.5, h=0.6, b=0.4, m=0.2, r=1.0)
    cap = ch.CapacityParams()
    dist = _dist()
    coupling = CouplingParams(sigma_to_alpha=0.4, alpha_to_sigma=0.6)
    traj = simulate_coupled(
        initial=(0.6, 5.0, 0.05),  # high capital, low wage
        t_span=(0.0, 50.0),
        base_eco=base_eco,
        base_capacity=cap,
        coupling=coupling,
        distribution=dist,
        promotion_baseline=0.45,
        n_points=501,
    )
    assert traj.alpha[-1] > traj.alpha[0]
