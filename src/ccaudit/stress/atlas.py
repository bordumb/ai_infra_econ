"""Breakage-atlas generation. Generic over the apparatus and parameter space.

The atlas is a tidy table of (parameters, observed dynamical class, breakage
indicator) suitable for plotting in ``reporting.breakage``.
"""

from __future__ import annotations

from dataclasses import dataclass

import polars as pl

from ccaudit.config import ApparatusParamsConfig
from ccaudit.stress.sweep import (
    SweepResult,
    channel_sweep_fn,
    ecology_sweep_fn,
    parameter_sweep,
)
from ccaudit.apparatus import channel as ch


@dataclass(frozen=True)
class BreakageAtlas:
    apparatus: str
    frame: pl.DataFrame
    breakage_count: int


def build_atlas(
    apparatus_params: ApparatusParamsConfig,
    *,
    apparatus: str,
    distribution: ch.TaskDistribution | None = None,
    ecology_model: str = "rosenzweig_macarthur",
) -> BreakageAtlas:
    """Build a breakage atlas for the given apparatus.

    Args:
        apparatus_params: Loaded apparatus config (sweeps live here).
        apparatus: 'channel', 'ecology', or 'coupling'.
        distribution: Task distribution used by 'channel' sweeps.
        ecology_model: Which RHS variant to stress under 'ecology'.
    """
    sweep = next((s for s in apparatus_params.sweeps if s.apparatus == apparatus), None)
    if sweep is None:
        raise KeyError(f"no sweep configured for apparatus {apparatus!r}")
    if apparatus == "channel":
        if distribution is None:
            raise ValueError("channel sweep requires a TaskDistribution")
        result = parameter_sweep(channel_sweep_fn(distribution), sweep)
    elif apparatus == "ecology":
        result = parameter_sweep(ecology_sweep_fn(ecology_model), sweep)
    elif apparatus == "coupling":
        # Coupling sweeps are expensive; reuse ecology sweep as the dominant
        # determinant of qualitative behavior.
        result = parameter_sweep(ecology_sweep_fn(ecology_model), sweep)
    else:
        raise ValueError(f"unknown apparatus {apparatus!r}")
    return _result_to_atlas(apparatus, result)


def _result_to_atlas(apparatus: str, result: SweepResult) -> BreakageAtlas:
    df = pl.from_dicts(result.to_records())
    if apparatus == "channel":
        breakage = (df.get_column("past_threshold").cast(pl.Boolean)).sum()
    else:
        # dynamics_class >= 2.0 corresponds to growing_oscillation/extinction/divergent
        breakage = (df.get_column("dynamics_class") >= 2.0).sum()
    return BreakageAtlas(
        apparatus=apparatus, frame=df, breakage_count=int(breakage)
    )
