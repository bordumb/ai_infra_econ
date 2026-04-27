"""Tests for temperature-deprecation handling in LLM clients."""

from __future__ import annotations

from ccaudit.adversarial.llm import _supports_temperature


def test_temperature_dropped_for_opus_4_7() -> None:
    assert _supports_temperature("claude-opus-4-7") is False


def test_temperature_dropped_for_sonnet_4_6() -> None:
    assert _supports_temperature("claude-sonnet-4-6") is False


def test_temperature_dropped_for_haiku_4_5() -> None:
    assert _supports_temperature("claude-haiku-4-5-20251001") is False


def test_temperature_kept_for_older_models() -> None:
    assert _supports_temperature("claude-3-5-sonnet-20241022") is True
    assert _supports_temperature("claude-3-opus-20240229") is True
