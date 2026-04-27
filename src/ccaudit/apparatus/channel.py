"""Apparatus 1 — Shannon channel-capacity formalization of pipeline collapse.

Pure functions only; no module state, no I/O. Stress sweeps live in
``ccaudit.stress.sweep`` and call into these.

Mathematical reference: essay §3.1.

The pipeline is a Shannon channel from a task distribution T to a skill
distribution S. The capacity bound is monotone in input variance V[T]; AI
substitution at intensity alpha reduces V[T]; reskilling improves the encoder
and so cannot recover the input-bound capacity.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


class TaskDistribution(BaseModel):
    """Discrete task distribution observed by an apprentice."""

    model_config = ConfigDict(frozen=True)

    task_ids: tuple[str, ...]
    weights: tuple[float, ...]
    skill_content: tuple[float, ...]

    def __len__(self) -> int:
        return len(self.task_ids)

    @property
    def normalized_weights(self) -> tuple[float, ...]:
        total = sum(self.weights)
        if total <= 0:
            raise ValueError("task weights must sum to a positive value")
        return tuple(w / total for w in self.weights)


class SubstitutionVector(BaseModel):
    """Per-task substitution intensity alpha_i in [0, 1]."""

    model_config = ConfigDict(frozen=True)

    task_ids: tuple[str, ...]
    alpha: tuple[float, ...]

    def lookup(self, task_id: str) -> float:
        for tid, a in zip(self.task_ids, self.alpha, strict=True):
            if tid == task_id:
                return a
        raise KeyError(task_id)


class CapacityParams(BaseModel):
    """Channel constants for the capacity bound C <= kappa * log(1 + V/N) + c0."""

    model_config = ConfigDict(frozen=True)

    kappa: float = Field(default=0.5, gt=0.0)
    c0: float = Field(default=0.0)
    noise: float = Field(default=1.0, gt=0.0)


VarianceFunctional = Literal["second_moment", "shannon_entropy", "weighted_range"]


@dataclass(frozen=True)
class DegradationPrediction:
    """Output of ``predict_pipeline_degradation``."""

    capacity_bound: float
    residual_variance: float
    substitution_intensity: float
    promotion_rate_predicted: float
    promotion_baseline: float
    past_threshold: bool


# ---------------------------------------------------------------------------
# Variance functionals
# ---------------------------------------------------------------------------


class VarianceFn(Protocol):
    def __call__(self, dist: TaskDistribution, sub: SubstitutionVector) -> float: ...


def task_distribution_variance(
    dist: TaskDistribution,
    sub: SubstitutionVector,
    *,
    functional: VarianceFunctional = "second_moment",
) -> float:
    """Residual variance of the apprentice-observed task distribution.

    Args:
        dist: The task distribution.
        sub: Per-task substitution intensities. Tasks not present in
            ``sub.task_ids`` are treated as alpha=0.
        functional: Which functional form to use. Configurable so adversarial
            sweeps can stress sensitivity to functional form.

    Returns:
        Non-negative residual variance.
    """
    weights = dist.normalized_weights
    sub_lookup = dict(zip(sub.task_ids, sub.alpha, strict=True))
    residual_weights: list[float] = []
    skills: list[float] = []
    total_residual = 0.0
    for tid, w, s in zip(dist.task_ids, weights, dist.skill_content, strict=True):
        a = sub_lookup.get(tid, 0.0)
        if not 0.0 <= a <= 1.0:
            raise ValueError(f"alpha for {tid} must be in [0,1]; got {a}")
        residual = w * (1.0 - a)
        residual_weights.append(residual)
        skills.append(s)
        total_residual += residual
    if total_residual <= 0.0:
        return 0.0
    norm = [rw / total_residual for rw in residual_weights]

    if functional == "second_moment":
        mean = sum(p * s for p, s in zip(norm, skills, strict=True))
        return float(sum(p * (s - mean) ** 2 for p, s in zip(norm, skills, strict=True)))
    if functional == "shannon_entropy":
        h = -sum(p * math.log(p) for p in norm if p > 0.0)
        return float(h)
    if functional == "weighted_range":
        active = [s for p, s in zip(norm, skills, strict=True) if p > 0.0]
        if not active:
            return 0.0
        return float(max(active) - min(active))
    raise ValueError(f"unknown variance functional: {functional!r}")


def aggregate_substitution_intensity(
    dist: TaskDistribution,
    sub: SubstitutionVector,
) -> float:
    """Weighted average alpha across the task distribution."""
    weights = dist.normalized_weights
    sub_lookup = dict(zip(sub.task_ids, sub.alpha, strict=True))
    total = 0.0
    for tid, w in zip(dist.task_ids, weights, strict=True):
        total += w * sub_lookup.get(tid, 0.0)
    return float(total)


# ---------------------------------------------------------------------------
# Capacity
# ---------------------------------------------------------------------------


def channel_capacity(
    variance: float,
    params: CapacityParams,
) -> float:
    """Gaussian channel-capacity upper bound.

    C <= kappa * (1/2) * log2(1 + V/N) + c0

    Returns 0 when ``variance`` is non-positive (a collapsed channel cannot
    carry information).
    """
    if variance <= 0.0:
        return float(params.c0)
    bits = 0.5 * math.log2(1.0 + variance / params.noise)
    return float(params.kappa * bits + params.c0)


def critical_alpha_threshold(
    dist: TaskDistribution,
    sub_grid: Sequence[float],
    capacity_floor: float,
    params: CapacityParams,
    *,
    functional: VarianceFunctional = "second_moment",
) -> float | None:
    """Smallest alpha (uniform across all tasks) at which capacity falls
    below ``capacity_floor``. Returns None if no point in the grid breaches
    the floor.
    """
    for alpha_uniform in sub_grid:
        sub = SubstitutionVector(
            task_ids=dist.task_ids,
            alpha=tuple(alpha_uniform for _ in dist.task_ids),
        )
        v = task_distribution_variance(dist, sub, functional=functional)
        if channel_capacity(v, params) < capacity_floor:
            return float(alpha_uniform)
    return None


# ---------------------------------------------------------------------------
# Pipeline degradation prediction
# ---------------------------------------------------------------------------


def predict_pipeline_degradation(
    dist: TaskDistribution,
    sub: SubstitutionVector,
    params: CapacityParams,
    promotion_baseline: float,
    *,
    capacity_floor: float = 0.05,
    functional: VarianceFunctional = "second_moment",
) -> DegradationPrediction:
    """Map (task distribution, substitution) to predicted promotion rate.

    The model: promotion rate is approximately linear in alpha in the early
    phase, accelerating past the threshold where residual capacity drops below
    ``capacity_floor``.

    Args:
        dist: Task distribution observed by apprentices pre-AI.
        sub: Per-task substitution intensities.
        params: Capacity-bound channel constants.
        promotion_baseline: Pre-AI apprentice-to-senior promotion rate
            (e.g., 0.45 for a profession with 45% reaching senior tier).
        capacity_floor: Capacity below which the channel is judged collapsed.
        functional: Variance functional form used.
    """
    if not 0.0 <= promotion_baseline <= 1.0:
        raise ValueError("promotion_baseline must be in [0,1]")
    v = task_distribution_variance(dist, sub, functional=functional)
    c = channel_capacity(v, params)
    alpha_bar = aggregate_substitution_intensity(dist, sub)

    past_threshold = c < capacity_floor

    linear_component = promotion_baseline * (1.0 - alpha_bar)
    if past_threshold:
        excess = max(capacity_floor - c, 0.0) / max(capacity_floor, 1e-9)
        accelerated = linear_component * math.exp(-2.0 * excess)
    else:
        accelerated = linear_component

    return DegradationPrediction(
        capacity_bound=c,
        residual_variance=v,
        substitution_intensity=alpha_bar,
        promotion_rate_predicted=max(accelerated, 0.0),
        promotion_baseline=promotion_baseline,
        past_threshold=past_threshold,
    )


# ---------------------------------------------------------------------------
# Adversarial helpers — variance-increasing AI substitution
# ---------------------------------------------------------------------------


def adversarial_variance_increase(
    dist: TaskDistribution,
    sub: SubstitutionVector,
    *,
    functional: VarianceFunctional = "second_moment",
) -> float:
    """Variance change V[after] - V[before] under the supplied substitution.

    Apparatus 1 predicts this is non-positive. The adversarial test is to find
    distributions and substitution patterns where it is *positive* — which
    would falsify the input-variance-collapse mechanism. Returns the signed
    delta; positive values are evidence against the apparatus.
    """
    zero = SubstitutionVector(task_ids=dist.task_ids, alpha=tuple(0.0 for _ in dist.task_ids))
    v_before = task_distribution_variance(dist, zero, functional=functional)
    v_after = task_distribution_variance(dist, sub, functional=functional)
    return float(v_after - v_before)
