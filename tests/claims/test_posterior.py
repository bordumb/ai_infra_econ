"""Tests for claim posterior updater."""

from __future__ import annotations

from datetime import date, datetime, timezone

from ccaudit.claims.posterior import (
    ClaimPosterior,
    render_posterior_report,
    update_claim,
)
from ccaudit.predictions.models import ScoringResult


def _result(pred_id, falsified, robustness="robust"):  # noqa: ANN001
    return ScoringResult(
        prediction_id=pred_id,
        falsified=falsified,
        p_falsified_now=1.0 if falsified else 0.0,
        p_falsified_by_window_end=1.0 if falsified else 0.0,
        evidence_used=(),
        robustness=robustness,
        sub_results=(),
        window_start=date(2026, 4, 1),
        window_end=date(2027, 4, 1),
        scored_at=datetime.now(timezone.utc),
    )


def test_update_claim_with_falsified_prediction_raises_posterior() -> None:
    claim = {
        "id": "claim_x",
        "prior_wrong": 0.5,
        "supporting_predictions": {"P1": 1.0},
    }
    out = update_claim(claim, {"P1": _result("P1", falsified=True)})
    assert out.posterior_wrong > 0.5


def test_update_claim_with_supportive_prediction_lowers_posterior() -> None:
    claim = {
        "id": "claim_x",
        "prior_wrong": 0.5,
        "supporting_predictions": {"P1": 1.0},
    }
    out = update_claim(claim, {"P1": _result("P1", falsified=False)})
    assert out.posterior_wrong < 0.5


def test_killshot_flips_posterior_to_high() -> None:
    claim = {
        "id": "claim_3",
        "prior_wrong": 0.1,
        "supporting_predictions": {"P5": 1.0},
        "killshot_predictions": ["P5"],
    }
    out = update_claim(claim, {"P5": _result("P5", falsified=True)})
    assert out.posterior_wrong >= 0.9
    assert "P5" in out.killshot_active


def test_meta_killshot() -> None:
    claim = {
        "id": "claim_4",
        "prior_wrong": 0.5,
        "supporting_predictions": {},
        "killshot_predictions": ["meta:credentialing_loosens"],
    }
    out = update_claim(claim, {}, meta_results={"credentialing_loosens": True})
    assert out.posterior_wrong >= 0.9


def test_render_posterior_report_table() -> None:
    posteriors = [
        ClaimPosterior(
            claim_id="claim_x", label="X", prior_wrong=0.5,
            posterior_wrong=0.7, contributing_predictions={"P1": "falsified"},
            killshot_active=[], notes="",
        )
    ]
    rep = render_posterior_report(posteriors)
    assert "claim_x" in rep or "X" in rep
    assert "0.50" in rep or "0.70" in rep
