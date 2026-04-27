"""Generic scoring of predictions defined in ``config/predictions.yaml``.

The scorer is prediction-agnostic: it walks the configured falsification tree,
dispatches each leaf to a registered predicate, and returns a structured
``ScoringResult``.

Robustness is checked by perturbing numeric leaf parameters by ``perturbation``
and verifying the falsification verdict is unchanged.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
from typing import Any

from ccaudit.config import FalsificationConditionConfig, PredictionConfig
from ccaudit.predictions.conditions import (
    COMPOSITE_TYPES,
    PREDICATE_REGISTRY,
    get_predicate,
    is_composite,
)
from ccaudit.predictions.models import (
    EvidenceBundle,
    PredicateResult,
    ScoringResult,
)


def _evaluate_node(
    node: FalsificationConditionConfig, evidence: EvidenceBundle
) -> tuple[bool | None, list[PredicateResult]]:
    if is_composite(node.type):
        if not node.conditions:
            raise ValueError(f"composite {node.type} requires conditions")
        sub_results: list[PredicateResult] = []
        truths: list[bool | None] = []
        for sub in node.conditions:
            t, sr = _evaluate_node(sub, evidence)
            truths.append(t)
            sub_results.extend(sr)
        if node.type == "composite_or":
            scoreable = [t for t in truths if t is not None]
            if not scoreable:
                return None, sub_results
            return any(scoreable), sub_results
        if node.type == "composite_and":
            scoreable = [t for t in truths if t is not None]
            if not scoreable:
                return None, sub_results
            return all(scoreable), sub_results
        raise ValueError(f"unknown composite {node.type}")

    # Leaf — must be a predicate node.
    if node.type not in {"predicate", *PREDICATE_REGISTRY.keys()}:
        raise ValueError(f"unknown condition type: {node.type}")
    predicate_name = node.predicate or node.type
    predicate = get_predicate(predicate_name)
    result = predicate(evidence, dict(node.parameters))
    return result.truth, [result]


def _perturb_node(
    node: FalsificationConditionConfig, factor: float
) -> FalsificationConditionConfig:
    """Recursively perturb numeric parameters by ``factor`` (multiplicative)."""
    if is_composite(node.type):
        return FalsificationConditionConfig(
            type=node.type,
            predicate=node.predicate,
            parameters=dict(node.parameters),
            conditions=[_perturb_node(c, factor) for c in node.conditions],
        )
    new_params: dict[str, Any] = {}
    for k, v in node.parameters.items():
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            new_params[k] = type(v)(v * factor) if v != 0 else v
        else:
            new_params[k] = v
    return FalsificationConditionConfig(
        type=node.type,
        predicate=node.predicate,
        parameters=new_params,
        conditions=[_perturb_node(c, factor) for c in node.conditions],
    )


def score_prediction(
    prediction: PredictionConfig,
    evidence: EvidenceBundle,
    *,
    strict: bool = True,
    perturbation: float = 0.20,
) -> ScoringResult:
    """Score one prediction against current evidence.

    Args:
        prediction: Prediction config (loaded from YAML).
        evidence: Evidence bundle for this prediction.
        strict: When True, reports only the configured-threshold verdict.
            When False, runs ± ``perturbation`` perturbations and the verdict
            must be stable for ``robustness="robust"``.
        perturbation: Multiplicative perturbation magnitude in (0, 1).
    """
    # Thread the prediction window into the evidence bundle so predicates
    # can distinguish "no event yet, window still open" from "window closed,
    # event never occurred."
    bundle = evidence.model_copy(
        update={
            "window_start": prediction.window.start,
            "window_end": prediction.window.end,
            "as_of": evidence.as_of or datetime.now(timezone.utc).date(),
        }
    )
    truth, sub_results = _evaluate_node(prediction.falsification, bundle)
    falsified = bool(truth) if truth is not None else False
    if truth is None:
        robustness = "unscoreable"
        p_now = 0.5
    else:
        p_now = 1.0 if falsified else 0.0
        if strict:
            robustness = "robust"
        else:
            high_node = _perturb_node(prediction.falsification, 1.0 + perturbation)
            low_node = _perturb_node(prediction.falsification, 1.0 - perturbation)
            high_truth, _ = _evaluate_node(high_node, bundle)
            low_truth, _ = _evaluate_node(low_node, bundle)
            robustness = (
                "robust"
                if (high_truth == truth and low_truth == truth)
                else "fragile"
            )

    p_by_end = _project_falsification_probability(p_now, sub_results)
    evidence_used = tuple(
        sorted({e for sr in sub_results for e in sr.evidence})
    )

    return ScoringResult(
        prediction_id=prediction.id,
        falsified=falsified,
        p_falsified_now=p_now,
        p_falsified_by_window_end=p_by_end,
        evidence_used=evidence_used,
        robustness=robustness,
        sub_results=tuple(sub_results),
        window_start=prediction.window.start,
        window_end=prediction.window.end,
        scored_at=datetime.now(timezone.utc),
    )


def _project_falsification_probability(
    p_now: float, sub: list[PredicateResult]
) -> float:
    """Naive projection: weight current evidence by sub-predicate scores.

    A genuinely calibrated forecast would require time-series modelling.
    This deliberately returns a lightly-smoothed P that is honest about
    uncertainty rather than over-confident.
    """
    if not sub:
        return p_now
    scores = [s.score for s in sub]
    avg = sum(scores) / len(scores)
    # Blend toward avg by 30% to reflect projection uncertainty.
    return 0.7 * p_now + 0.3 * avg


__all__ = ["score_prediction"]
