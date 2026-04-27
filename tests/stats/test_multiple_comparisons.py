"""Tests for multiple-comparisons correction."""

from __future__ import annotations

from ccaudit.stats.multiple_comparisons import (
    adjust_all,
    benjamini_hochberg_adjust,
    bonferroni_adjust,
    holm_adjust,
)


def test_bonferroni() -> None:
    p = [0.01, 0.02, 0.03, 0.04]
    adj = bonferroni_adjust(p)
    assert adj == [0.04, 0.08, 0.12, 0.16]


def test_bonferroni_clipped_at_one() -> None:
    p = [0.5, 0.6]
    assert bonferroni_adjust(p) == [1.0, 1.0]


def test_holm() -> None:
    p = [0.01, 0.04, 0.03, 0.005]
    adj = holm_adjust(p)
    assert len(adj) == 4
    # Holm-adjusted values should be ≥ raw values for each position
    assert all(a >= b for a, b in zip(adj, p, strict=True))


def test_benjamini_hochberg() -> None:
    p = [0.001, 0.008, 0.039, 0.041, 0.042]
    adj = benjamini_hochberg_adjust(p)
    assert all(0.0 <= a <= 1.0 for a in adj)


def test_adjust_all_returns_all_methods() -> None:
    p = [0.01, 0.02]
    out = adjust_all(p)
    assert "raw" in out and "bonferroni" in out and "holm" in out and "benjamini_hochberg" in out
