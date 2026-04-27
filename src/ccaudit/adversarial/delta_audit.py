"""Delta-audit module: claim x prior pairwise critique."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

from ccaudit.adversarial.llm import LLMClient
from ccaudit.config import NamedPriorConfig, OriginalityClaimConfig


@dataclass(frozen=True)
class DeltaAuditResult:
    claim_id: str
    prior_id: str
    delta_strength: float  # 0=delta is illusory, 1=delta is robust
    failure_modes: list[str]
    rationale: str


@dataclass(frozen=True)
class DeltaAuditReport:
    results: list[DeltaAuditResult]


async def audit_delta(
    claim: OriginalityClaimConfig,
    prior: NamedPriorConfig,
    llm: LLMClient,
    *,
    model: str = "claude-opus-4-7",
) -> DeltaAuditResult:
    system = (
        "You are an adversarial reviewer auditing whether a claimed delta against "
        "a named prior holds. Return JSON with keys 'delta_strength' (0..1), "
        "'failure_modes' (string list), 'rationale' (string)."
    )
    user = (
        f"CLAIM ID: {claim.id}\nCLAIM LABEL: {claim.label}\n"
        f"DELTA SUMMARY: {claim.delta_summary}\n\n"
        f"PRIOR ID: {prior.id}\nPRIOR CITATION: {prior.citation}\n"
        f"PRIOR YEAR: {prior.year}\nPRIOR SUMMARY: {prior.claim_summary}\n\n"
        "Treat any apparent delta as a hypothesis under hostile review.\n"
        "Return JSON ONLY."
    )
    resp = await llm.complete(
        model=model, system=system, user=user, max_tokens=1024, temperature=0.2
    )
    strength, modes, rationale = _parse_delta_json(resp.text)
    return DeltaAuditResult(
        claim_id=claim.id,
        prior_id=prior.id,
        delta_strength=strength,
        failure_modes=modes,
        rationale=rationale,
    )


async def run_delta_audit(
    claim_prior_pairs: list[tuple[OriginalityClaimConfig, NamedPriorConfig]],
    *,
    llm: LLMClient,
    concurrency: int = 4,
) -> DeltaAuditReport:
    sem = asyncio.Semaphore(concurrency)

    async def _audit(
        pair: tuple[OriginalityClaimConfig, NamedPriorConfig],
    ) -> DeltaAuditResult:
        async with sem:
            return await audit_delta(pair[0], pair[1], llm)

    results = list(await asyncio.gather(*[_audit(p) for p in claim_prior_pairs]))
    return DeltaAuditReport(results=results)


def _parse_delta_json(text: str) -> tuple[float, list[str], str]:
    import json
    import re

    m = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not m:
        return 0.5, [], text.strip()
    try:
        payload = json.loads(m.group(0))
        return (
            float(payload.get("delta_strength", 0.5)),
            list(payload.get("failure_modes", [])),
            str(payload.get("rationale", "")),
        )
    except (ValueError, TypeError):
        return 0.5, [], text.strip()
