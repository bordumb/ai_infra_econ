"""Sobol sensitivity decomposition over an apparatus or prediction scoring.

Wraps SALib so callers pass in a callable + parameter ranges and get back a
dict of first-order and total-order indices per parameter.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from SALib.analyze import sobol as sobol_analyze
from SALib.sample import sobol as sobol_sample


@dataclass(frozen=True)
class SobolReport:
    parameter_names: list[str]
    first_order: list[float]
    total_order: list[float]
    confidence_first: list[float]
    confidence_total: list[float]
    samples: int


def sobol_decomposition(
    fn: Callable[[dict[str, float]], float],
    parameter_bounds: dict[str, tuple[float, float]],
    *,
    samples: int = 1024,
    seed: int = 0,
) -> SobolReport:
    """Sobol decomposition of a scalar function over named parameters.

    Args:
        fn: Function from parameter dict to a scalar metric (e.g. final
            capacity_bound or hopf detection probability).
        parameter_bounds: Map ``name -> (low, high)``.
        samples: Base sample count (SALib will produce N*(2D+2) total).
        seed: Determinism.
    """
    names = list(parameter_bounds.keys())
    problem = {
        "num_vars": len(names),
        "names": names,
        "bounds": [list(parameter_bounds[n]) for n in names],
    }
    X = sobol_sample.sample(problem, N=samples, calc_second_order=False, seed=seed)
    Y = np.empty(X.shape[0], dtype=float)
    for i in range(X.shape[0]):
        Y[i] = fn({n: float(v) for n, v in zip(names, X[i], strict=True)})
    Si = sobol_analyze.analyze(problem, Y, calc_second_order=False, print_to_console=False)
    return SobolReport(
        parameter_names=names,
        first_order=list(map(float, Si["S1"])),
        total_order=list(map(float, Si["ST"])),
        confidence_first=list(map(float, Si["S1_conf"])),
        confidence_total=list(map(float, Si["ST_conf"])),
        samples=int(X.shape[0]),
    )
