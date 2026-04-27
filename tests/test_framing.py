"""Tests for framing extraction."""

from __future__ import annotations

import pytest

from ccaudit.adversarial.llm import StaticLLMClient
from ccaudit.framing import (
    _parse_framing_response,
    classify_framing,
    disagreement,
)


def test_parse_framing_response_valid_json() -> None:
    out = _parse_framing_response('{"framing": "efficiency", "confidence": 0.85, "supporting_quotes": ["right-sizing capex"]}')
    assert out.framing == "efficiency"
    assert out.confidence == 0.85
    assert "right-sizing capex" in out.supporting_quotes


def test_parse_framing_response_invalid_returns_unknown() -> None:
    out = _parse_framing_response("not json at all")
    assert out.framing == "unknown"
    assert out.confidence == 0.0


@pytest.mark.asyncio
async def test_classify_framing_round_trip() -> None:
    canned = '{"framing": "growth", "confidence": 0.9, "supporting_quotes": ["AI build-out"]}'
    llm = StaticLLMClient({"TRANSCRIPT": canned})
    rec = {
        "entity_id": "msft",
        "fiscal_quarter": "FY2025-Q2",
        "transcript_text": "Capital expenditures continue to scale...",
        "transcript_url": "https://x",
    }
    out = await classify_framing(rec, llm)
    assert out.framing == "growth"
    assert out.confidence == 0.9


@pytest.mark.asyncio
async def test_disagreement_between_primary_and_skeptic() -> None:
    primary_canned = '{"framing": "efficiency", "confidence": 0.7, "supporting_quotes": []}'
    skeptic_canned = '{"framing": "growth", "confidence": 0.6, "supporting_quotes": []}'
    primary_llm = StaticLLMClient({"RUBRIC": primary_canned})
    skeptic_llm = StaticLLMClient({"PREFER": skeptic_canned})
    rec = {"entity_id": "msft", "fiscal_quarter": "Q1",
           "transcript_text": "x", "transcript_url": "x"}
    p = await classify_framing(rec, primary_llm, skeptic=False)
    s = await classify_framing(rec, skeptic_llm, skeptic=True)
    assert disagreement(p, s) is True
