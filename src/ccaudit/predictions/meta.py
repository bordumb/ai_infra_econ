"""Cross-domain consistency meta-predicates (fn-3.8).

Each meta-predicate takes the full set of current ScoringResults and
returns a PredicateResult. They check for essay-named invalidating
patterns:

- p3_precedes_p1_temporal_inversion
- china_ruptures_before_us
- credentialing_loosens_not_tightens
- energy_realization_above_75pct (the essay's "single highest-leverage
  observation that would invalidate the cross-domain structure")
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ccaudit.predictions.models import EvidenceBundle, PredicateResult, ScoringResult


MetaPredicate = Callable[[dict[str, ScoringResult], dict[str, EvidenceBundle]], PredicateResult]

META_REGISTRY: dict[str, MetaPredicate] = {}


def register_meta(name: str) -> Callable[[MetaPredicate], MetaPredicate]:
    def decorator(fn: MetaPredicate) -> MetaPredicate:
        if name in META_REGISTRY:
            raise ValueError(f"meta-predicate {name!r} already registered")
        META_REGISTRY[name] = fn
        return fn
    return decorator


def get_meta(name: str) -> MetaPredicate:
    if name not in META_REGISTRY:
        raise KeyError(f"unknown meta-predicate {name!r}; registered: {sorted(META_REGISTRY)}")
    return META_REGISTRY[name]


def _earliest_evidence_date(result: ScoringResult) -> Any:
    if not result.evidence_used:
        return None
    return result.scored_at


@register_meta("p3_precedes_p1_temporal_inversion")
def p3_precedes_p1_temporal_inversion(
    results: dict[str, ScoringResult],
    bundles: dict[str, EvidenceBundle] | None = None,
) -> PredicateResult:
    p1 = next((r for k, r in results.items() if "P1" in k), None)
    p3 = next((r for k, r in results.items() if "P3" in k), None)
    if p1 is None or p3 is None or not p1.falsified or not p3.falsified:
        return PredicateResult(name="p3_precedes_p1_temporal_inversion",
                                truth=False, score=0.0)
    p1_date = _earliest_evidence_date(p1)
    p3_date = _earliest_evidence_date(p3)
    if p1_date is None or p3_date is None:
        return PredicateResult(name="p3_precedes_p1_temporal_inversion",
                                truth=None, score=0.5)
    inverted = p3_date < p1_date
    return PredicateResult(
        name="p3_precedes_p1_temporal_inversion",
        truth=inverted, score=1.0 if inverted else 0.0,
        notes=("P3 evidence preceded P1 evidence",) if inverted else (),
    )


@register_meta("china_ruptures_before_us")
def china_ruptures_before_us(
    results: dict[str, ScoringResult],
    bundles: dict[str, EvidenceBundle] | None = None,
) -> PredicateResult:
    p4 = next((r for k, r in results.items() if "P4" in k), None)
    if p4 is None or p4.robustness == "unscoreable":
        return PredicateResult(name="china_ruptures_before_us",
                                truth=None, score=0.5)
    # If P4 (US-first asymmetry) was falsified, China ruptured first.
    return PredicateResult(
        name="china_ruptures_before_us",
        truth=p4.falsified,
        score=1.0 if p4.falsified else 0.0,
    )


@register_meta("credentialing_loosens_not_tightens")
def credentialing_loosens_not_tightens(
    results: dict[str, ScoringResult],
    bundles: dict[str, EvidenceBundle] | None = None,
) -> PredicateResult:
    p7 = next((r for k, r in results.items() if "P7" in k), None)
    if p7 is None or p7.robustness == "unscoreable":
        return PredicateResult(name="credentialing_loosens_not_tightens",
                                truth=None, score=0.5)
    return PredicateResult(
        name="credentialing_loosens_not_tightens",
        truth=p7.falsified,
        score=1.0 if p7.falsified else 0.0,
    )


@register_meta("energy_realization_above_75pct")
def energy_realization_above_75pct(
    results: dict[str, ScoringResult],
    bundles: dict[str, EvidenceBundle] | None = None,
) -> PredicateResult:
    """The essay's single highest-leverage falsifier."""
    p5 = next((r for k, r in results.items() if "P5" in k), None)
    if p5 is None or p5.robustness == "unscoreable":
        return PredicateResult(name="energy_realization_above_75pct",
                                truth=None, score=0.5,
                                notes=("highest-leverage falsifier",))
    return PredicateResult(
        name="energy_realization_above_75pct",
        truth=p5.falsified,
        score=1.0 if p5.falsified else 0.0,
        notes=("highest-leverage falsifier",),
    )


def evaluate_all_meta(
    results: dict[str, ScoringResult],
    bundles: dict[str, EvidenceBundle] | None = None,
) -> dict[str, PredicateResult]:
    """Run every registered meta-predicate."""
    return {name: pred(results, bundles) for name, pred in META_REGISTRY.items()}


def meta_killshots_active(meta_results: dict[str, PredicateResult]) -> dict[str, bool]:
    """Compact bool map suitable for claims-posterior killshot lookup."""
    return {name: bool(pr.truth) for name, pr in meta_results.items()}
