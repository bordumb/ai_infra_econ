"""Red-team critique runner. One pass = one separate report.

The runner does NOT aggregate critiques across passes. Aggregation hides
information (per the prompt's discipline rule).
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from ccaudit.adversarial.llm import LLMClient, LLMResponse
from ccaudit.config import CritiquePassConfig


@dataclass(frozen=True)
class CritiqueResult:
    pass_id: str
    model: str
    prompt_system: str
    prompt_user: str
    response_text: str
    input_tokens: int
    output_tokens: int
    started_at: datetime
    finished_at: datetime


def render_pass_prompt(
    pass_config: CritiquePassConfig,
    template_text: str,
    essay_text: str,
    pre_commitment_text: str,
) -> tuple[str, str]:
    """Render system + user prompts from a template and pass config."""
    user = (
        template_text
        .replace("{{role}}", pass_config.role.strip())
        .replace("{{instruction}}", pass_config.instruction.strip())
        .replace("{{target_sections}}", ", ".join(pass_config.target_sections))
        .replace("{{essay}}", essay_text)
        .replace("{{pre_commitment}}", pre_commitment_text)
    )
    system = (
        f"You are running critique pass {pass_config.id!r}. {pass_config.role.strip()}\n"
        "Treat clean confirmation as a failure. Find specific, quotable failures."
    )
    return system, user


def load_template(path: Path) -> str:
    return path.read_text(encoding="utf-8")


async def run_critique_pass(
    pass_config: CritiquePassConfig,
    template_text: str,
    essay_text: str,
    pre_commitment_text: str,
    *,
    llm: LLMClient,
) -> CritiqueResult:
    started = datetime.now(timezone.utc)
    system, user = render_pass_prompt(
        pass_config, template_text, essay_text, pre_commitment_text
    )
    resp: LLMResponse = await llm.complete(
        model=pass_config.model,
        system=system,
        user=user,
        max_tokens=pass_config.max_tokens,
        temperature=pass_config.temperature,
    )
    finished = datetime.now(timezone.utc)
    return CritiqueResult(
        pass_id=pass_config.id,
        model=resp.model,
        prompt_system=system,
        prompt_user=user,
        response_text=resp.text,
        input_tokens=resp.input_tokens,
        output_tokens=resp.output_tokens,
        started_at=started,
        finished_at=finished,
    )


async def run_all_passes(
    pass_configs: list[CritiquePassConfig],
    *,
    essay_text: str,
    pre_commitment_text: str,
    template_dir: Path,
    llm: LLMClient,
    concurrency: int = 4,
) -> list[CritiqueResult]:
    sem = asyncio.Semaphore(concurrency)

    async def _run(p: CritiquePassConfig) -> CritiqueResult:
        async with sem:
            template = load_template(template_dir / p.template)
            return await run_critique_pass(
                p, template, essay_text, pre_commitment_text, llm=llm
            )

    return list(await asyncio.gather(*[_run(p) for p in pass_configs]))
