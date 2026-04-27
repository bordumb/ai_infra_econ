"""Generic parameter-sweep functions, parameterized by the apparatus to stress.

The same sweep machinery exercises the Shannon channel, Rosenzweig predator-prey,
and the coupled system. Adding a new sweep = editing ``apparatus_params.yaml``;
the code below is unchanged.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

import numpy as np

from ccaudit.apparatus import channel as ch
from ccaudit.apparatus import ecology as ec
from ccaudit.config import ApparatusSweepConfig, ParameterRange


SweepOutcome = dict[str, float]
SweepFn = Callable[[dict[str, float]], SweepOutcome]


@dataclass(frozen=True)
class SweepResult:
    apparatus: str
    points: list[dict[str, float]]
    outcomes: list[SweepOutcome]

    def to_records(self) -> list[dict[str, Any]]:
        merged: list[dict[str, Any]] = []
        for p, o in zip(self.points, self.outcomes, strict=True):
            merged.append({**p, **o})
        return merged


def _grid(ranges: list[ParameterRange]) -> list[dict[str, float]]:
    arrays = []
    for r in ranges:
        if r.log:
            arrays.append(np.geomspace(max(r.low, 1e-9), r.high, r.points))
        else:
            arrays.append(np.linspace(r.low, r.high, r.points))
    mesh = np.meshgrid(*arrays, indexing="ij")
    flat = [m.ravel() for m in mesh]
    points: list[dict[str, float]] = []
    for i in range(flat[0].size):
        points.append({r.name: float(flat[j][i]) for j, r in enumerate(ranges)})
    return points


def parameter_sweep(
    fn: SweepFn,
    sweep: ApparatusSweepConfig,
) -> SweepResult:
    """Evaluate ``fn`` at every grid point in ``sweep`` (Cartesian product)."""
    points = _grid(sweep.ranges)
    outcomes: list[SweepOutcome] = []
    for p in points:
        merged = {**sweep.fixed, **p}
        outcomes.append(fn(merged))
    return SweepResult(apparatus=sweep.apparatus, points=points, outcomes=outcomes)


# ---------------------------------------------------------------------------
# Apparatus-specific adapters (still generic in the sense that they accept
# the parameter dict the sweep produces).
# ---------------------------------------------------------------------------


def channel_sweep_fn(distribution: ch.TaskDistribution) -> SweepFn:
    """Sweep adapter for Apparatus 1."""

    def evaluate(params: dict[str, float]) -> SweepOutcome:
        alpha = float(params.get("alpha", 0.0))
        kappa = float(params.get("kappa", 0.5))
        c0 = float(params.get("c0", 0.0))
        baseline = float(params.get("promotion_baseline", 0.45))
        sub = ch.SubstitutionVector(
            task_ids=distribution.task_ids,
            alpha=tuple(alpha for _ in distribution.task_ids),
        )
        cap = ch.CapacityParams(kappa=kappa, c0=c0)
        deg = ch.predict_pipeline_degradation(distribution, sub, cap, baseline)
        return {
            "capacity_bound": deg.capacity_bound,
            "residual_variance": deg.residual_variance,
            "promotion_rate_predicted": deg.promotion_rate_predicted,
            "past_threshold": float(deg.past_threshold),
        }

    return evaluate


def ecology_sweep_fn(model_name: str = "rosenzweig_macarthur") -> SweepFn:
    rhs = ec.get_rhs(model_name)

    def evaluate(params: dict[str, float]) -> SweepOutcome:
        eco_params = ec.EcologyParams(
            r=float(params.get("r", 1.0)),
            K_W=float(params.get("K_W", 10.0)),
            a=float(params.get("a", 0.5)),
            h=float(params.get("h", 0.6)),
            b=float(params.get("b", 0.4)),
            m=float(params.get("m", 0.2)),
        )
        traj = ec.simulate(rhs, (1.0, 0.5), (0.0, 600.0), eco_params, n_points=2401)
        cls = ec.classify_dynamics(traj, settle_fraction=0.5)
        analytic = ec.rm_hopf_threshold(eco_params) if model_name == "rosenzweig_macarthur" else float("nan")
        return {
            "dynamics_class": _class_to_float(cls),
            "analytic_hopf_threshold": float(analytic),
            "final_w": float(traj.w[-1]),
            "final_k": float(traj.k[-1]),
        }

    return evaluate


_CLASS_CODES = {
    "fixed_point": 0.0,
    "limit_cycle": 1.0,
    "growing_oscillation": 2.0,
    "extinction": 3.0,
    "divergent": 4.0,
    "ambiguous": 5.0,
}


def _class_to_float(cls: str) -> float:
    return _CLASS_CODES.get(cls, 5.0)


# ---------------------------------------------------------------------------
# Goodness-of-fit comparison across candidate ecology models
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ModelComparisonReport:
    candidate: str
    sse: float
    n: int
    aic: float


def goodness_of_fit_comparison(
    candidate_models: Iterable[str],
    params: ec.EcologyParams,
    initial: ec.State,
    observed_t: np.ndarray,
    observed_w: np.ndarray,
) -> list[ModelComparisonReport]:
    """Bayesian-flavored comparison via SSE → AIC across candidate RHS models.

    All candidates are scored against the same observed series, with the same
    initial condition and base parameters. A candidate that fits worse than RM
    here is informative — RM has fewer free parameters than e.g. Wang-Hu.
    """
    results: list[ModelComparisonReport] = []
    n = int(observed_w.size)
    k_params = 6  # treat all candidates as sharing the parameter count
    for name in candidate_models:
        fit = ec.fit_score(name, params, initial, observed_w, observed_t)
        sigma2 = max(fit.sse / max(n, 1), 1e-12)
        aic = 2 * k_params + n * np.log(sigma2)
        results.append(
            ModelComparisonReport(candidate=name, sse=fit.sse, n=n, aic=float(aic))
        )
    return sorted(results, key=lambda r: r.aic)
