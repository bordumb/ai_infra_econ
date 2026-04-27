"""Tests for delta audit with a static fake LLM."""

from __future__ import annotations

import pytest

from ccaudit.adversarial.delta_audit import audit_delta, run_delta_audit
from ccaudit.adversarial.llm import StaticLLMClient
from ccaudit.config import NamedPriorConfig, OriginalityClaimConfig


def _claim() -> OriginalityClaimConfig:
    return OriginalityClaimConfig(
        id="claim_3", label="Autophagic", delta_summary="RM with inverted predation"
    )


def _prior() -> NamedPriorConfig:
    return NamedPriorConfig(
        id="wang_hu",
        citation="Wang & Hu 2026",
        year=2026,
        claim_summary="Generalized LV with inverted predation direction",
    )


@pytest.mark.asyncio
async def test_audit_delta_returns_structured_result() -> None:
    llm = StaticLLMClient(
        {"CLAIM ID": '{"delta_strength": 0.4, "failure_modes": ["overlap"], "rationale": "..."}'}
    )
    out = await audit_delta(_claim(), _prior(), llm)
    assert out.delta_strength == 0.4
    assert out.failure_modes == ["overlap"]


@pytest.mark.asyncio
async def test_run_delta_audit_collects_pairs() -> None:
    llm = StaticLLMClient(
        {"CLAIM ID": '{"delta_strength": 0.7, "failure_modes": [], "rationale": "ok"}'}
    )
    rep = await run_delta_audit([(_claim(), _prior())], llm=llm)
    assert len(rep.results) == 1
    assert rep.results[0].delta_strength == 0.7
