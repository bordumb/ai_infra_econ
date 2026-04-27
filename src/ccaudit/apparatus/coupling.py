"""Apparatus 3 — joint state-space coupling of Apparatus 1 and Apparatus 2.

Tests whether coupling produces qualitatively new behavior (state-space
dimensions interacting) or merely additive effects (running the two apparatuses
independently and summing).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from pydantic import BaseModel, ConfigDict, Field
from scipy.integrate import solve_ivp

from ccaudit.apparatus import channel as ch
from ccaudit.apparatus import ecology as ec


CoupledState = tuple[float, float, float]


class CouplingParams(BaseModel):
    """Coupling between sigma in Apparatus 2 and alpha in Apparatus 1."""

    model_config = ConfigDict(frozen=True)

    sigma_to_alpha: float = Field(
        default=0.4,
        description=(
            "How strongly increases in alpha (channel substitution) push "
            "K_W upward in the ecology system, per essay coupling note."
        ),
    )
    alpha_to_sigma: float = Field(
        default=0.3,
        description=(
            "How strongly the prey-stock ratio (K/W) feeds back to alpha. "
            "Captures: declining wage base → senior capital intensifies "
            "substitution → alpha rises."
        ),
    )


@dataclass(frozen=True)
class CoupledTrajectory:
    t: np.ndarray
    w: np.ndarray
    k: np.ndarray
    alpha: np.ndarray
    success: bool
    message: str


def coupled_rhs_factory(
    base_eco: ec.EcologyParams,
    base_capacity: ch.CapacityParams,
    coupling: CouplingParams,
    distribution: ch.TaskDistribution,
    promotion_baseline: float,
) -> Callable[[float, np.ndarray], np.ndarray]:
    """Build a 3D RHS over (W, K, alpha).

    alpha follows a slow logistic tracking dynamic toward a ratio-driven
    equilibrium; W and K follow Rosenzweig-MacArthur with K_W modulated by alpha.
    """

    base_kw = base_eco.K_W

    def rhs(t: float, y: np.ndarray) -> np.ndarray:
        del t
        w, k, alpha = float(y[0]), float(y[1]), float(np.clip(y[2], 0.0, 0.999))
        k_w_eff = base_kw * (1.0 + coupling.sigma_to_alpha * alpha)
        eco_p = base_eco.model_copy(update={"K_W": k_w_eff})
        dw, dk = ec.rosenzweig_macarthur_rhs(0.0, (w, k), eco_p)

        ratio = k / max(w, 1e-6)
        alpha_target = float(np.tanh(coupling.alpha_to_sigma * ratio))
        d_alpha = 0.05 * (alpha_target - alpha)

        # Channel feedback: when alpha rises, predicted promotion rate falls,
        # which (via labor-supply curtailment) reduces the prey carrying base.
        sub = ch.SubstitutionVector(
            task_ids=distribution.task_ids,
            alpha=tuple(alpha for _ in distribution.task_ids),
        )
        # capacity_floor=0 here: we only want the linear effect of alpha on
        # the prey growth term during the joint dynamics. The acceleration
        # regime is exercised explicitly by stress sweeps.
        deg = ch.predict_pipeline_degradation(
            distribution,
            sub,
            base_capacity,
            promotion_baseline,
            capacity_floor=0.0,
        )
        # Feed degradation into prey growth as a multiplicative penalty.
        scaling = max(deg.promotion_rate_predicted / max(promotion_baseline, 1e-6), 0.05)
        dw *= scaling

        return np.asarray([dw, dk, d_alpha], dtype=float)

    return rhs


def simulate_coupled(
    initial: CoupledState,
    t_span: tuple[float, float],
    base_eco: ec.EcologyParams,
    base_capacity: ch.CapacityParams,
    coupling: CouplingParams,
    distribution: ch.TaskDistribution,
    promotion_baseline: float,
    *,
    n_points: int = 4001,
) -> CoupledTrajectory:
    rhs = coupled_rhs_factory(
        base_eco, base_capacity, coupling, distribution, promotion_baseline
    )
    t_eval = np.linspace(t_span[0], t_span[1], n_points)
    sol = solve_ivp(
        rhs,
        t_span=t_span,
        y0=np.asarray(initial, dtype=float),
        t_eval=t_eval,
        method="RK45",
        rtol=1e-7,
        atol=1e-9,
        max_step=(t_span[1] - t_span[0]) / 50.0,
    )
    return CoupledTrajectory(
        t=sol.t,
        w=sol.y[0],
        k=sol.y[1],
        alpha=sol.y[2],
        success=bool(sol.success),
        message=str(sol.message),
    )


def coupling_is_qualitative(
    coupled: CoupledTrajectory,
    uncoupled_w: np.ndarray,
    uncoupled_k: np.ndarray,
    *,
    relative_tolerance: float = 0.10,
) -> bool:
    """Compare coupled vs uncoupled trajectories on the (W, K) projection.

    Returns True if the coupled trajectory deviates from the uncoupled one by
    more than ``relative_tolerance`` in normalized RMSE — i.e., the coupling
    is doing something the additive composition cannot reproduce.
    """
    n = min(len(coupled.w), len(uncoupled_w))
    if n < 2:
        return False
    delta_w = coupled.w[:n] - uncoupled_w[:n]
    delta_k = coupled.k[:n] - uncoupled_k[:n]
    norm_w = float(np.sqrt(np.mean(uncoupled_w[:n] ** 2)) + 1e-9)
    norm_k = float(np.sqrt(np.mean(uncoupled_k[:n] ** 2)) + 1e-9)
    rmse_w = float(np.sqrt(np.mean(delta_w**2))) / norm_w
    rmse_k = float(np.sqrt(np.mean(delta_k**2))) / norm_k
    return (rmse_w > relative_tolerance) or (rmse_k > relative_tolerance)
