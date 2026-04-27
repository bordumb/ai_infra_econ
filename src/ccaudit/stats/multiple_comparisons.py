"""Multiple-comparisons correction (fn-4.3).

With ~thousands of effective tests across predicates × thresholds × stress
sweeps, raw p-values produce ~50 spurious "findings" at p<0.05 in 1000
tests. Apply Bonferroni / Holm / Benjamini-Hochberg corrections.
"""

from __future__ import annotations


def bonferroni_adjust(p_values: list[float]) -> list[float]:
    n = len(p_values)
    return [min(p * n, 1.0) for p in p_values]


def holm_adjust(p_values: list[float]) -> list[float]:
    n = len(p_values)
    indexed = sorted(enumerate(p_values), key=lambda x: x[1])
    adjusted = [0.0] * n
    running_max = 0.0
    for rank, (orig_idx, p) in enumerate(indexed):
        adj = min(p * (n - rank), 1.0)
        running_max = max(running_max, adj)
        adjusted[orig_idx] = running_max
    return adjusted


def benjamini_hochberg_adjust(p_values: list[float]) -> list[float]:
    """BH-FDR correction."""
    n = len(p_values)
    indexed = sorted(enumerate(p_values), key=lambda x: x[1])
    adjusted = [0.0] * n
    running_min = 1.0
    # Walk from largest p to smallest; running min keeps adjusted monotone.
    for rank in range(n - 1, -1, -1):
        orig_idx, p = indexed[rank]
        adj = min(p * n / (rank + 1), 1.0)
        running_min = min(running_min, adj)
        adjusted[orig_idx] = running_min
    return adjusted


def adjust_all(p_values: list[float]) -> dict[str, list[float]]:
    return {
        "raw": list(p_values),
        "bonferroni": bonferroni_adjust(p_values),
        "holm": holm_adjust(p_values),
        "benjamini_hochberg": benjamini_hochberg_adjust(p_values),
    }
