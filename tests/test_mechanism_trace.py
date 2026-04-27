"""Tests for mechanism-trace verification."""

from __future__ import annotations

from datetime import date, datetime, timezone

import pytest

from ccaudit.adversarial.llm import StaticLLMClient
from ccaudit.mechanism_trace import (
    mechanism_weight,
    render_trace_report,
    verify_mechanism,
)
from ccaudit.predictions.models import ScoringResult


def _r(falsified):  # noqa: ANN001
    return ScoringResult(
        prediction_id="P1", falsified=falsified,
        p_falsified_now=1.0 if falsified else 0.0,
        p_falsified_by_window_end=1.0 if falsified else 0.0,
        evidence_used=(), robustness="robust", sub_results=(),
        window_start=date(2026, 4, 1), window_end=date(2027, 4, 1),
        scored_at=datetime.now(timezone.utc),
    )


@pytest.mark.asyncio
async def test_verify_mechanism_skips_when_not_falsified() -> None:
    llm = StaticLLMClient({})
    out = await verify_mechanism({"id": "P1"}, _r(False), evidence_text="x", llm=llm)
    assert out.outcome_observed is False


@pytest.mark.asyncio
async def test_verify_mechanism_returns_match_when_primary_says_so() -> None:
    canned = '{"mechanism_match": "matches", "rationale": "consistent with conspicuous-production framing"}'
    llm = StaticLLMClient({"PREDICTION": canned})
    out = await verify_mechanism({"id": "P1"}, _r(True), evidence_text="x", llm=llm)
    assert out.mechanism_match == "matches"


def test_mechanism_weight() -> None:
    assert mechanism_weight("matches") == 1.0
    assert mechanism_weight("ambiguous") == 0.5
    assert mechanism_weight("contradicts") == 0.0


def test_render_empty() -> None:
    rep = render_trace_report([])
    assert "No falsified" in rep


@pytest.mark.asyncio
async def test_verify_mechanism_accepts_pydantic_indicators_object() -> None:
    """Regression: cli.py used to pass the Pydantic MechanismIndicators
    model directly, which crashed with `'MechanismIndicators' object has no
    attribute 'get'`. verify_mechanism must accept either a dict OR the
    Pydantic model.
    """
    from ccaudit.config import MechanismIndicators

    canned = '{"mechanism_match": "matches", "rationale": "ok"}'
    llm = StaticLLMClient({"PREDICTION": canned})
    indicators = MechanismIndicators(
        positive=["consistent with conspicuous-production framing"],
        negative=["preceded by tariff shock"],
    )
    out = await verify_mechanism(
        {"id": "P1", "text": "test", "mechanism": "claim_2",
         "mechanism_indicators": indicators},
        _r(True), evidence_text="x", llm=llm,
    )
    assert out.mechanism_match == "matches"


@pytest.mark.asyncio
async def test_verify_mechanism_accepts_none_indicators() -> None:
    """Regression: predictions without mechanism_indicators must not crash."""
    canned = '{"mechanism_match": "ambiguous", "rationale": "no indicators"}'
    llm = StaticLLMClient({"PREDICTION": canned})
    out = await verify_mechanism(
        {"id": "P1", "text": "test", "mechanism": "claim_x",
         "mechanism_indicators": None},
        _r(True), evidence_text="x", llm=llm,
    )
    assert out.mechanism_match == "ambiguous"
