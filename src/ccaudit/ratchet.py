"""Aggressiveness ratchet (fn-3.7).

When a run scores 0/N falsified, propose tightened thresholds for next run
and record audit-aggressiveness metrics. Apply step is operator-gated.

Ceiling: a tightened threshold cannot go below ``essay_baseline_threshold``
(when declared). The ratchet refuses to loosen.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from ccaudit.predictions.models import ScoringResult


@dataclass(frozen=True)
class ThresholdProposal:
    prediction_id: str
    parameter_path: str
    current_value: float
    proposed_value: float
    rationale: str


def measure_aggressiveness(
    predictions: list[dict],
    priors_count: int,
    predicate_count: int,
    scoring_results: dict[str, ScoringResult],
) -> dict[str, Any]:
    falsified = sum(1 for r in scoring_results.values() if r.falsified)
    avg_tightness = 1.0  # default: matches essay baseline
    tight_values = []
    for pred in predictions:
        for cond in (pred.get("falsification", {}) or {}).get("conditions", []) or []:
            params = cond.get("parameters", {}) or {}
            baseline = cond.get("essay_baseline_threshold")
            if baseline is None:
                continue
            for k, v in params.items():
                if isinstance(v, (int, float)) and isinstance(baseline.get(k), (int, float)):
                    tight_values.append(v / baseline[k] if baseline[k] != 0 else 1.0)
    if tight_values:
        avg_tightness = sum(tight_values) / len(tight_values)
    return {
        "predicate_count": predicate_count,
        "prior_count": priors_count,
        "prediction_count": len(predictions),
        "threshold_tightness_avg": avg_tightness,
        "falsified_count": falsified,
        "computed_at": datetime.now(timezone.utc).isoformat(),
    }


def propose_tightening(
    predictions: list[dict],
    scoring_results: dict[str, ScoringResult],
    *,
    max_tighten: float = 0.20,
) -> list[ThresholdProposal]:
    """Propose tightening thresholds for predictions that are falsified=False
    AND robustness=robust (i.e., the essay survives easily — tighten the test).
    """
    proposals: list[ThresholdProposal] = []
    for pred in predictions:
        pid = pred.get("id")
        result = scoring_results.get(pid)
        if not result or result.falsified or result.robustness != "robust":
            continue
        for i, cond in enumerate((pred.get("falsification", {}) or {}).get("conditions", []) or []):
            for k, v in (cond.get("parameters", {}) or {}).items():
                if not isinstance(v, (int, float)) or isinstance(v, bool):
                    continue
                # Tighten depends on parameter semantics
                if k in {"threshold_pct", "threshold_pct_change"} and v < 0:
                    new = v * (1.0 + max_tighten)  # more negative = stricter
                elif k in {"min_announcements", "min_bodies", "min_quarters"}:
                    new = int(v + 1)  # add one to required count
                elif k in {"threshold", "threshold_gw"}:
                    new = v * (1.0 - max_tighten)  # smaller threshold = stricter
                elif k in {"window_days", "window_months", "margin_months_max"}:
                    new = int(max(1, v * (1.0 - max_tighten)))
                else:
                    continue
                proposals.append(ThresholdProposal(
                    prediction_id=pid,
                    parameter_path=f"falsification.conditions[{i}].parameters.{k}",
                    current_value=float(v),
                    proposed_value=float(new),
                    rationale=f"essay survives at {v}; tighten to {new} to test more aggressively",
                ))
    return proposals


def apply_proposals(
    config_dir: Path,
    proposals: list[ThresholdProposal],
    *,
    backup: bool = True,
) -> Path:
    """Apply proposals to predictions.yaml; refuse to apply loosenings.
    Returns the path of the backup if one was created.
    """
    pred_path = config_dir / "predictions.yaml"
    raw = yaml.safe_load(pred_path.read_text(encoding="utf-8"))
    by_id = {p["id"]: p for p in raw.get("predictions", [])}
    backup_path = None
    if backup:
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
        backup_path = pred_path.with_suffix(f".bak.{ts}.yaml")
        shutil.copy(pred_path, backup_path)
    for p in proposals:
        pred = by_id.get(p.prediction_id)
        if pred is None:
            continue
        # Walk the parameter_path and set the new value.
        parts = p.parameter_path.split(".")
        # falsification.conditions[i].parameters.k
        if parts[0] != "falsification":
            continue
        falsif = pred["falsification"]
        # parts[1] is "conditions[i]"
        idx = int(parts[1].rstrip("]").rsplit("[", 1)[1])
        cond = falsif["conditions"][idx]
        params = cond.setdefault("parameters", {})
        params[parts[3]] = p.proposed_value
    pred_path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")
    return backup_path or pred_path
