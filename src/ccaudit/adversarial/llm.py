"""Minimal LLM client protocol used by red-team and prior-art modules.

The protocol stays narrow so tests can drop in fakes; the live Anthropic
implementation is selected by the CLI.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class LLMResponse:
    text: str
    model: str
    input_tokens: int
    output_tokens: int


# Models for which Anthropic deprecated the `temperature` parameter.
# When the model matches, we omit the field from the API call entirely.
TEMPERATURE_DEPRECATED_PREFIXES: tuple[str, ...] = (
    "claude-opus-4-7",
    "claude-opus-4-6",  # opus-4.6 also deprecated this
    "claude-sonnet-4-6",
    "claude-haiku-4-5",
)


def _supports_temperature(model: str) -> bool:
    return not any(model.startswith(p) for p in TEMPERATURE_DEPRECATED_PREFIXES)


class LLMClient(Protocol):
    async def complete(
        self,
        *,
        model: str,
        system: str,
        user: str,
        max_tokens: int = 4096,
        temperature: float = 0.3,
    ) -> LLMResponse: ...


class AnthropicLLMClient:
    """Thin async wrapper over the official Anthropic SDK."""

    def __init__(self, api_key: str | None = None) -> None:
        from anthropic import AsyncAnthropic

        self._client = AsyncAnthropic(api_key=api_key)

    async def complete(
        self,
        *,
        model: str,
        system: str,
        user: str,
        max_tokens: int = 4096,
        temperature: float = 0.3,
    ) -> LLMResponse:
        kwargs = {
            "model": model,
            "max_tokens": max_tokens,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        }
        if _supports_temperature(model):
            kwargs["temperature"] = temperature
        msg = await self._client.messages.create(**kwargs)
        text = "".join(
            block.text for block in msg.content if getattr(block, "type", "") == "text"
        )
        return LLMResponse(
            text=text,
            model=msg.model,
            input_tokens=msg.usage.input_tokens,
            output_tokens=msg.usage.output_tokens,
        )


class OpenAILLMClient:
    """Thin async wrapper over the OpenAI Python SDK (cross-model robustness)."""

    def __init__(self, api_key: str | None = None) -> None:
        from openai import AsyncOpenAI
        self._client = AsyncOpenAI(api_key=api_key)

    async def complete(
        self,
        *,
        model: str,
        system: str,
        user: str,
        max_tokens: int = 4096,
        temperature: float = 0.3,
    ) -> LLMResponse:
        kwargs = {
            "model": model,
            "max_tokens": max_tokens,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        # Some OpenAI models also deprecated temperature; only include when
        # the model name doesn't match a known-deprecated prefix.
        if not any(model.startswith(p) for p in ("o1", "o3", "o4", "o5")):
            kwargs["temperature"] = temperature
        msg = await self._client.chat.completions.create(**kwargs)
        text = msg.choices[0].message.content or ""
        return LLMResponse(
            text=text, model=msg.model,
            input_tokens=msg.usage.prompt_tokens if msg.usage else 0,
            output_tokens=msg.usage.completion_tokens if msg.usage else 0,
        )


class GoogleLLMClient:
    """Thin async wrapper over google-genai (cross-model robustness)."""

    def __init__(self, api_key: str | None = None) -> None:
        from google import genai
        self._client = genai.Client(api_key=api_key) if api_key else genai.Client()

    async def complete(
        self,
        *,
        model: str,
        system: str,
        user: str,
        max_tokens: int = 4096,
        temperature: float = 0.3,
    ) -> LLMResponse:
        # google-genai SDK is sync; wrap in run_in_executor for async.
        import asyncio
        loop = asyncio.get_event_loop()
        prompt = f"{system}\n\n{user}"
        result = await loop.run_in_executor(
            None,
            lambda: self._client.models.generate_content(
                model=model, contents=prompt,
            ),
        )
        text = getattr(result, "text", "") or ""
        return LLMResponse(text=text, model=model, input_tokens=0, output_tokens=0)


class CrossModelLLMClient:
    """Run prompts through multiple model families and collect agreement."""

    def __init__(self, clients: dict[str, "LLMClient"]) -> None:
        self._clients = clients

    async def complete_all(
        self,
        *,
        models: dict[str, str],  # vendor -> model_name
        system: str, user: str,
        max_tokens: int = 4096, temperature: float = 0.3,
    ) -> dict[str, LLMResponse]:
        out: dict[str, LLMResponse] = {}
        for vendor, client in self._clients.items():
            model = models.get(vendor, "default")
            out[vendor] = await client.complete(
                model=model, system=system, user=user,
                max_tokens=max_tokens, temperature=temperature,
            )
        return out


def jaccard_agreement(responses: dict[str, LLMResponse]) -> float:
    """Compute pairwise-average Jaccard agreement on word-token overlap."""
    if len(responses) < 2:
        return 1.0
    items = list(responses.values())
    pairs = []
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            a = set(items[i].text.lower().split())
            b = set(items[j].text.lower().split())
            if not a or not b:
                pairs.append(0.0)
                continue
            pairs.append(len(a & b) / len(a | b))
    return sum(pairs) / max(len(pairs), 1)


class StaticLLMClient:
    """Deterministic test client returning canned text per (model, prompt-prefix)."""

    def __init__(self, replies: dict[str, str] | None = None) -> None:
        self._replies = replies or {}

    async def complete(
        self,
        *,
        model: str,
        system: str,
        user: str,
        max_tokens: int = 4096,
        temperature: float = 0.3,
    ) -> LLMResponse:
        del max_tokens, temperature
        key = next((k for k in self._replies if k in user or k in system), "default")
        text = self._replies.get(key, "[fake-llm] no critique generated")
        return LLMResponse(
            text=text,
            model=model,
            input_tokens=len(system) + len(user),
            output_tokens=len(text),
        )
