"""Apparatus 2 — Rosenzweig-MacArthur predator-prey with sigma-enrichment.

Pure functions plus Pydantic schemas. Multiple RHS variants (RM, Lotka-Volterra,
ratio-dependent, MacArthur consumer-resource, Goodwin, Wang-Hu inverted) are
exposed by the same simulator and evaluator so Bayesian model comparison
operates over them uniformly.

Mathematical reference: essay §3.2.

State convention:
    state = (W, K)
        W = aggregate cognitive-worker wage income (prey)
        K = capital stock of AI infrastructure (predator)
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field
from scipy.integrate import solve_ivp


State = tuple[float, float]
RHSFunction = Callable[[float, State, "EcologyParams"], State]


# ---------------------------------------------------------------------------
# Parameters
# ---------------------------------------------------------------------------


class EcologyParams(BaseModel):
    """Parameters shared across ecological variants.

    Not every variant uses every parameter; unused params are ignored.
    """

    model_config = ConfigDict(frozen=True)

    r: float = Field(default=1.0, gt=0.0, description="prey intrinsic growth rate")
    K_W: float = Field(default=10.0, gt=0.0, description="prey carrying capacity")
    a: float = Field(default=0.5, gt=0.0, description="predation rate")
    h: float = Field(default=0.6, ge=0.0, description="handling time (Type II)")
    b: float = Field(default=0.4, gt=0.0, description="conversion efficiency")
    m: float = Field(default=0.2, gt=0.0, description="predator mortality")
    sigma: float = Field(default=0.0, ge=0.0, description="optional coupling parameter")


# ---------------------------------------------------------------------------
# Right-hand sides — all pure functions
# ---------------------------------------------------------------------------


def rosenzweig_macarthur_rhs(t: float, state: State, p: EcologyParams) -> State:
    """Logistic prey, Type II functional response. Essay's Apparatus 2."""
    del t
    w, k = state
    growth = p.r * w * (1.0 - w / p.K_W)
    predation = p.a * w * k / (1.0 + p.a * p.h * w)
    return (growth - predation, p.b * predation - p.m * k)


def lotka_volterra_rhs(t: float, state: State, p: EcologyParams) -> State:
    """Classic Lotka-Volterra (no carrying capacity, linear functional response)."""
    del t
    w, k = state
    return (p.r * w - p.a * w * k, p.b * p.a * w * k - p.m * k)


def ratio_dependent_rhs(t: float, state: State, p: EcologyParams) -> State:
    """Arditi-Ginzburg ratio-dependent functional response."""
    del t
    w, k = state
    if w + p.h * k <= 0.0:
        return (0.0, 0.0)
    growth = p.r * w * (1.0 - w / p.K_W)
    predation = p.a * w * k / (w + p.h * k)
    return (growth - predation, p.b * predation - p.m * k)


def macarthur_consumer_resource_rhs(t: float, state: State, p: EcologyParams) -> State:
    """MacArthur consumer-resource: logistic prey, Type I (linear) response."""
    del t
    w, k = state
    growth = p.r * w * (1.0 - w / p.K_W)
    predation = p.a * w * k
    return (growth - predation, p.b * predation - p.m * k)


def goodwin_rhs(t: float, state: State, p: EcologyParams) -> State:
    """Goodwin growth-cycle (predator = wage share, prey = employment).

    Reparameterized to share the (W, K) interface so the evaluator can compare
    on the same axes. Use ``r`` as productivity growth, ``a`` as wage-Phillips
    slope, ``b`` as profit-investment elasticity, ``m`` as depreciation.
    """
    del t
    w, k = state
    return (p.r * w - p.a * w * k, p.b * w * k - p.m * k)


def wang_hu_rhs(t: float, state: State, p: EcologyParams) -> State:
    """Wang & Hu (arXiv:2601.03547, 2026) — predation direction INVERTED.

    AI capital here functions as prey stimulating physical capital. Included
    explicitly because the essay's Claim 3 names this as the closest formal
    prior with the wrong predation direction; goodness-of-fit comparison must
    include it.
    """
    del t
    w, k = state
    growth = p.r * w * (1.0 - w / p.K_W)
    stim = p.a * w * k / (1.0 + p.a * p.h * w)
    return (growth + p.b * stim, p.b * stim - p.m * k)


RHS_REGISTRY: dict[str, RHSFunction] = {
    "rosenzweig_macarthur": rosenzweig_macarthur_rhs,
    "lotka_volterra": lotka_volterra_rhs,
    "ratio_dependent": ratio_dependent_rhs,
    "macarthur_consumer_resource": macarthur_consumer_resource_rhs,
    "goodwin": goodwin_rhs,
    "wang_hu": wang_hu_rhs,
}


def get_rhs(name: str) -> RHSFunction:
    if name not in RHS_REGISTRY:
        raise KeyError(
            f"unknown ecology model {name!r}; choices: {sorted(RHS_REGISTRY)}"
        )
    return RHS_REGISTRY[name]


# ---------------------------------------------------------------------------
# Simulation
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Trajectory:
    t: np.ndarray
    w: np.ndarray
    k: np.ndarray
    success: bool
    message: str


def simulate(
    rhs: RHSFunction,
    initial: State,
    t_span: tuple[float, float],
    params: EcologyParams,
    *,
    n_points: int = 4001,
    method: str = "RK45",
) -> Trajectory:
    """Integrate the supplied RHS over t_span with dense output."""
    t_eval = np.linspace(t_span[0], t_span[1], n_points)

    def _wrapped(t: float, y: np.ndarray) -> np.ndarray:
        dw, dk = rhs(t, (float(y[0]), float(y[1])), params)
        return np.asarray([dw, dk], dtype=float)

    sol = solve_ivp(
        _wrapped,
        t_span=t_span,
        y0=np.asarray(initial, dtype=float),
        t_eval=t_eval,
        method=method,
        rtol=1e-7,
        atol=1e-9,
        max_step=(t_span[1] - t_span[0]) / 50.0,
    )
    return Trajectory(
        t=sol.t,
        w=sol.y[0],
        k=sol.y[1],
        success=bool(sol.success),
        message=str(sol.message),
    )


# ---------------------------------------------------------------------------
# Equilibrium and Hopf detection (RM-specific closed form)
# ---------------------------------------------------------------------------


def rm_interior_equilibrium(p: EcologyParams) -> State | None:
    """Closed-form interior equilibrium for Rosenzweig-MacArthur.

    Returns None when the predator is unviable (b <= m*h) or W* exceeds K_W
    (no biologically meaningful equilibrium).
    """
    if p.b <= p.m * p.h:
        return None
    w_star = p.m / (p.a * (p.b - p.m * p.h))
    if w_star <= 0.0 or w_star >= p.K_W:
        return None
    k_star = p.r * (1.0 - w_star / p.K_W) * (1.0 + p.a * p.h * w_star) / p.a
    return (float(w_star), float(k_star))


def rm_hopf_threshold(p: EcologyParams) -> float:
    """Critical K_W above which the RM equilibrium loses local stability.

    Derived from the Jacobian-trace condition (essay §3.2):
        K_W_crit = 1 / (a*h) + 2 W*
    """
    eq = rm_interior_equilibrium(p)
    if eq is None:
        return math.nan
    w_star, _ = eq
    return 1.0 / (p.a * p.h) + 2.0 * w_star


@dataclass(frozen=True)
class HopfResult:
    threshold_value: float | None
    sweep_param: str
    sweep_values: list[float]
    real_parts: list[float]


def find_hopf_threshold_numeric(
    rhs: RHSFunction,
    base_params: EcologyParams,
    sweep_param: str,
    sweep_range: tuple[float, float],
    *,
    points: int = 41,
    initial: State = (1.0, 0.5),
    settle: float = 200.0,
    measure_window: float = 200.0,
) -> HopfResult:
    """Detect Hopf-style destabilization by amplitude growth.

    For each value in the sweep, integrate to ``settle``, then measure the
    amplitude over ``measure_window``. The threshold is the smallest sweep
    value at which the amplitude exceeds 5% of the mean — a coarse but
    parameter-free indicator that works for any RHS.
    """
    if sweep_param not in EcologyParams.model_fields:
        raise KeyError(f"unknown EcologyParams field {sweep_param!r}")
    sweep_values = list(np.linspace(sweep_range[0], sweep_range[1], points))
    real_parts: list[float] = []
    threshold: float | None = None
    for v in sweep_values:
        params = base_params.model_copy(update={sweep_param: v})
        traj = simulate(
            rhs,
            initial,
            (0.0, settle + measure_window),
            params,
            n_points=int((settle + measure_window) * 4),
        )
        if not traj.success:
            real_parts.append(math.nan)
            continue
        mask = traj.t >= settle
        w_window = traj.w[mask]
        if w_window.size == 0:
            real_parts.append(math.nan)
            continue
        amp = float(w_window.max() - w_window.min())
        mean = float(abs(w_window.mean()) + 1e-12)
        rel_amp = amp / mean
        real_parts.append(rel_amp)
        if threshold is None and rel_amp > 0.05:
            threshold = float(v)
    return HopfResult(
        threshold_value=threshold,
        sweep_param=sweep_param,
        sweep_values=sweep_values,
        real_parts=real_parts,
    )


# ---------------------------------------------------------------------------
# Dynamics classification
# ---------------------------------------------------------------------------

DynamicsClass = Literal[
    "fixed_point",
    "limit_cycle",
    "growing_oscillation",
    "extinction",
    "divergent",
    "ambiguous",
]


def classify_dynamics(
    traj: Trajectory,
    *,
    settle_fraction: float = 0.5,
    extinction_threshold: float = 1e-3,
    divergence_threshold: float = 1e6,
    growth_ratio: float = 1.5,
) -> DynamicsClass:
    """Classify a trajectory into a coarse dynamical category.

    Args:
        traj: The trajectory to classify.
        settle_fraction: Fraction of the trajectory to ignore as transient.
        extinction_threshold: |W|, |K| below this in the late window → extinction.
        divergence_threshold: any |W| or |K| above this → divergent.
        growth_ratio: late-window amplitude / early-window amplitude above this
            → growing oscillation.
    """
    if not traj.success:
        return "ambiguous"
    n = len(traj.t)
    if n < 10:
        return "ambiguous"
    if (np.abs(traj.w).max() > divergence_threshold) or (
        np.abs(traj.k).max() > divergence_threshold
    ):
        return "divergent"
    cut = int(n * settle_fraction)
    late_w = traj.w[cut:]
    late_k = traj.k[cut:]
    if (np.abs(late_w).max() < extinction_threshold) or (
        np.abs(late_k).max() < extinction_threshold
    ):
        return "extinction"
    early_w = traj.w[: max(cut, 1)]
    early_amp = float(early_w.max() - early_w.min()) + 1e-12
    late_amp = float(late_w.max() - late_w.min()) + 1e-12
    rel_amp = late_amp / (abs(float(late_w.mean())) + 1e-12)
    if late_amp > growth_ratio * early_amp:
        return "growing_oscillation"
    if rel_amp > 0.05:
        return "limit_cycle"
    return "fixed_point"


# ---------------------------------------------------------------------------
# Goodness-of-fit utilities
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FitResult:
    model: str
    sse: float
    n: int


def fit_score(
    rhs_name: str,
    params: EcologyParams,
    initial: State,
    observed_w: np.ndarray,
    observed_t: np.ndarray,
) -> FitResult:
    """Sum-of-squared-errors fit of W(t) under a given model + params.

    Used by ``ccaudit.stress.sweep.goodness_of_fit_comparison``.
    """
    rhs = get_rhs(rhs_name)
    traj = simulate(
        rhs,
        initial,
        (float(observed_t.min()), float(observed_t.max())),
        params,
        n_points=max(len(observed_t) * 4, 1001),
    )
    interpolated = np.interp(observed_t, traj.t, traj.w)
    sse = float(np.sum((interpolated - observed_w) ** 2))
    return FitResult(model=rhs_name, sse=sse, n=int(observed_w.size))
