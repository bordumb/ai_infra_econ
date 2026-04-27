"""Tests for stress sweeps."""

from __future__ import annotations

import numpy as np

from ccaudit.apparatus import channel as ch
from ccaudit.apparatus import ecology as ec
from ccaudit.config import ApparatusSweepConfig, ParameterRange
from ccaudit.stress.sweep import (
    channel_sweep_fn,
    ecology_sweep_fn,
    goodness_of_fit_comparison,
    parameter_sweep,
)


def _dist() -> ch.TaskDistribution:
    return ch.TaskDistribution(
        task_ids=("a", "b", "c", "d"),
        weights=(0.4, 0.3, 0.2, 0.1),
        skill_content=(0.1, 0.4, 0.6, 0.95),
    )


def test_channel_sweep_returns_grid_of_outcomes() -> None:
    cfg = ApparatusSweepConfig(
        apparatus="channel",
        ranges=[
            ParameterRange(name="alpha", low=0.0, high=0.9, log=False, points=10),
        ],
        fixed={"kappa": 0.5, "promotion_baseline": 0.45},
    )
    result = parameter_sweep(channel_sweep_fn(_dist()), cfg)
    assert len(result.points) == 10
    assert all("capacity_bound" in o for o in result.outcomes)


def test_ecology_sweep_grid_size() -> None:
    cfg = ApparatusSweepConfig(
        apparatus="ecology",
        ranges=[ParameterRange(name="K_W", low=1.0, high=5.0, points=4)],
        fixed={"a": 0.5, "h": 0.6, "b": 0.4, "m": 0.2, "r": 1.0},
    )
    result = parameter_sweep(ecology_sweep_fn("rosenzweig_macarthur"), cfg)
    assert len(result.outcomes) == 4
    assert all("dynamics_class" in o for o in result.outcomes)


def test_goodness_of_fit_ranks_models() -> None:
    p = ec.EcologyParams(K_W=4.0, a=0.5, h=0.6, b=0.4, m=0.2, r=1.0)
    rhs = ec.get_rhs("rosenzweig_macarthur")
    traj = ec.simulate(rhs, (0.6, 0.4), (0.0, 60.0), p, n_points=601)
    obs_t = traj.t[::20]
    obs_w = traj.w[::20]
    rep = goodness_of_fit_comparison(
        ["rosenzweig_macarthur", "lotka_volterra", "wang_hu"],
        p,
        (0.6, 0.4),
        obs_t,
        obs_w,
    )
    # RM should be the best (lowest AIC).
    assert rep[0].candidate == "rosenzweig_macarthur"
    assert rep[0].aic <= rep[-1].aic
