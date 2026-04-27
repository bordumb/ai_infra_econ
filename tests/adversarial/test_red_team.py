"""Tests for red-team runner with a static fake LLM."""

from __future__ import annotations

import pytest

from ccaudit.adversarial.llm import StaticLLMClient
from ccaudit.adversarial.red_team import render_pass_prompt, run_critique_pass
from ccaudit.config import CritiquePassConfig


@pytest.mark.asyncio
async def test_render_substitutes_template_fields() -> None:
    cfg = CritiquePassConfig(
        id="marx_test",
        role="You are a Marxist.",
        instruction="Find Veblenian failures.",
        target_sections=["section_2"],
    )
    template = "{{role}} :: {{instruction}} :: SECTIONS={{target_sections}}\nESSAY=\n{{essay}}"
    sys_p, user_p = render_pass_prompt(cfg, template, "ESSAY_TEXT", "PC_TEXT")
    assert "Marxist" in sys_p
    assert "Find Veblenian failures." in user_p
    assert "section_2" in user_p
    assert "ESSAY_TEXT" in user_p


@pytest.mark.asyncio
async def test_static_llm_runs_pass() -> None:
    cfg = CritiquePassConfig(
        id="marx_test",
        role="You are a Marxist.",
        instruction="Find failures.",
        target_sections=["section_2"],
    )
    template = "{{role}}\n{{instruction}}\n{{essay}}"
    llm = StaticLLMClient({"Marxist": "Found 3 failures: A, B, C"})
    result = await run_critique_pass(
        cfg, template, "ESSAY", "PC", llm=llm
    )
    assert result.response_text == "Found 3 failures: A, B, C"
    assert result.pass_id == "marx_test"
    assert result.input_tokens > 0
