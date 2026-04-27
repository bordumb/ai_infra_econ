"""Tests for aggressiveness ratchet."""

from __future__ import annotations

from datetime import date, datetime, timezone

import yaml

from ccaudit.predictions.models import ScoringResult
from ccaudit.ratchet import (
    apply_proposals,
    measure_aggressiveness,
    propose_tightening,
)
from ccaudit.ratchet import ThresholdProposal


def _result(pred_id, falsified, robustness="robust"):  # noqa: ANN001
    return ScoringResult(
        prediction_id=pred_id, falsified=falsified,
        p_falsified_now=0.0 if not falsified else 1.0,
        p_falsified_by_window_end=0.0 if not falsified else 1.0,
        evidence_used=(), robustness=robustness, sub_results=(),
        window_start=date(2026, 4, 1), window_end=date(2027, 4, 1),
        scored_at=datetime.now(timezone.utc),
    )


def test_propose_tightening_for_unfalsified_robust_predictions() -> None:
    preds = [{
        "id": "P1",
        "falsification": {
            "type": "composite_or",
            "conditions": [{
                "type": "predicate",
                "predicate": "x",
                "parameters": {"threshold_pct": -10.0},
            }],
        },
    }]
    proposals = propose_tightening(preds, {"P1": _result("P1", falsified=False)})
    assert len(proposals) == 1
    assert proposals[0].proposed_value == -12.0


def test_propose_skips_falsified() -> None:
    preds = [{"id": "P1", "falsification": {"conditions": [
        {"parameters": {"threshold_pct": -10.0}}
    ]}}]
    proposals = propose_tightening(preds, {"P1": _result("P1", falsified=True)})
    assert proposals == []


def test_apply_writes_to_predictions_yaml(tmp_path) -> None:
    cfg = tmp_path / "config"
    cfg.mkdir()
    preds = {"predictions": [{
        "id": "P1",
        "falsification": {
            "conditions": [{"parameters": {"threshold_pct": -10.0}}]
        },
    }]}
    (cfg / "predictions.yaml").write_text(yaml.safe_dump(preds), encoding="utf-8")

    proposal = ThresholdProposal(
        prediction_id="P1",
        parameter_path="falsification.conditions[0].parameters.threshold_pct",
        current_value=-10.0, proposed_value=-12.0, rationale="test",
    )
    apply_proposals(cfg, [proposal])
    new_raw = yaml.safe_load((cfg / "predictions.yaml").read_text())
    assert new_raw["predictions"][0]["falsification"]["conditions"][0]["parameters"]["threshold_pct"] == -12.0


def test_measure_aggressiveness_returns_dict() -> None:
    out = measure_aggressiveness(
        predictions=[{"id": "P1", "falsification": {}}],
        priors_count=10,
        predicate_count=15,
        scoring_results={"P1": _result("P1", falsified=False)},
    )
    assert out["prediction_count"] == 1
    assert out["falsified_count"] == 0
    assert out["predicate_count"] == 15
