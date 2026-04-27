"""Tests for cross-model LLM robustness."""

from __future__ import annotations

import pytest

from ccaudit.adversarial.llm import (
    CrossModelLLMClient,
    LLMResponse,
    StaticLLMClient,
    jaccard_agreement,
)


@pytest.mark.asyncio
async def test_cross_model_calls_all_clients() -> None:
    clients = {
        "anthropic": StaticLLMClient({"default": "anthropic finding A"}),
        "openai": StaticLLMClient({"default": "openai finding A"}),
    }
    cross = CrossModelLLMClient(clients)
    out = await cross.complete_all(
        models={"anthropic": "x", "openai": "y"},
        system="s", user="u",
    )
    assert "anthropic" in out and "openai" in out


def test_jaccard_agreement_high_when_responses_share_tokens() -> None:
    responses = {
        "a": LLMResponse(text="finding x is concerning", model="m", input_tokens=0, output_tokens=0),
        "b": LLMResponse(text="finding x is concerning", model="m", input_tokens=0, output_tokens=0),
    }
    assert jaccard_agreement(responses) == 1.0


def test_jaccard_agreement_low_when_responses_diverge() -> None:
    responses = {
        "a": LLMResponse(text="alpha beta gamma", model="m", input_tokens=0, output_tokens=0),
        "b": LLMResponse(text="x y z", model="m", input_tokens=0, output_tokens=0),
    }
    assert jaccard_agreement(responses) == 0.0


def test_jaccard_single_response_returns_one() -> None:
    responses = {"a": LLMResponse(text="x", model="m", input_tokens=0, output_tokens=0)}
    assert jaccard_agreement(responses) == 1.0
