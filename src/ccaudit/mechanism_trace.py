"""Mechanism-trace verification (fn-4.4).

When a prediction is falsified at the *outcome* level (P1 fires because
MSFT cut capex >10%), verify the *mechanism* matches the essay's claim
(was the cut caused by conspicuous-production stress, or by an exogenous
shock like a tariff)?

LLM-mediated verification with a skeptic counter-pass to detect
over-confident "mechanism matches" classifications.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Literal

from ccaudit.adversarial.llm import LLMClient
from ccaudit.predictions.models import ScoringResult


MechanismVerdict = Literal["matches", "contradicts", "ambiguous"]


@dataclass(frozen=True)
class MechanismTraceResult:
    prediction_id: str
    outcome_observed: bool
    mechanism_match: MechanismVerdict
    skeptic_match: MechanismVerdict
    disagreement: bool
    rationale: str
    skeptic_rationale: str


async def verify_mechanism(
    prediction: dict,
    result: ScoringResult,
    *,
    evidence_text: str,
    llm: LLMClient,
    model: str = "claude-opus-4-7",
) -> MechanismTraceResult:
    if not result.falsified:
        return MechanismTraceResult(
            prediction_id=prediction["id"], outcome_observed=False,
            mechanism_match="ambiguous", skeptic_match="ambiguous",
            disagreement=False, rationale="prediction not falsified",
            skeptic_rationale="",
        )
    # Accept either a plain dict OR a Pydantic MechanismIndicators model.
    # Don't assume `.get()` — Pydantic models don't have it.
    indicators = prediction.get("mechanism_indicators") or {}
    if hasattr(indicators, "model_dump"):
        indicators = indicators.model_dump()
    elif not isinstance(indicators, dict):
        indicators = {}
    pos = "; ".join(indicators.get("positive", []) or [])
    neg = "; ".join(indicators.get("negative", []) or [])
    base_user = (
        f"PREDICTION: {prediction.get('text', prediction['id'])}\n"
        f"MECHANISM: {prediction.get('mechanism', 'unspecified')}\n"
        f"POSITIVE INDICATORS (consistent with mechanism): {pos}\n"
        f"NEGATIVE INDICATORS (suggesting exogenous cause): {neg}\n"
        f"OBSERVED EVIDENCE:\n{evidence_text}\n\n"
        "Return JSON: {mechanism_match: matches|contradicts|ambiguous, rationale: str}"
    )
    primary_system = (
        "You verify whether a falsified prediction's MECHANISM matches the "
        "essay's claimed cause, distinct from the OUTCOME. Return JSON only."
    )
    skeptic_system = (
        "You are a skeptical verifier who PREFERS exogenous explanations "
        "(tariffs, supply chains, regulation) over essay-mechanism claims. "
        "Return JSON only."
    )
    primary = await llm.complete(model=model, system=primary_system, user=base_user, max_tokens=512, temperature=0.1)
    skeptic = await llm.complete(model=model, system=skeptic_system, user=base_user, max_tokens=512, temperature=0.1)
    p_match, p_reason = _parse_verdict(primary.text)
    s_match, s_reason = _parse_verdict(skeptic.text)
    return MechanismTraceResult(
        prediction_id=prediction["id"], outcome_observed=True,
        mechanism_match=p_match, skeptic_match=s_match,
        disagreement=(p_match != s_match),
        rationale=p_reason, skeptic_rationale=s_reason,
    )


def _parse_verdict(text: str) -> tuple[MechanismVerdict, str]:
    m = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not m:
        return "ambiguous", text.strip()
    try:
        payload = json.loads(m.group(0))
    except (ValueError, TypeError):
        return "ambiguous", text.strip()
    verdict = payload.get("mechanism_match", "ambiguous")
    if verdict not in {"matches", "contradicts", "ambiguous"}:
        verdict = "ambiguous"
    return verdict, str(payload.get("rationale", ""))


def render_trace_report(traces: list[MechanismTraceResult]) -> str:
    lines = ["# Mechanism-trace verification\n"]
    if not traces:
        lines.append("_No falsified predictions to trace._\n")
        return "\n".join(lines)
    lines.append("| Prediction | Outcome | Primary | Skeptic | Disagree | Rationale |")
    lines.append("|---|---|---|---|---|---|")
    for t in traces:
        lines.append(
            f"| {t.prediction_id} | {'✓' if t.outcome_observed else '—'} | {t.mechanism_match} | "
            f"{t.skeptic_match} | {'YES' if t.disagreement else ''} | "
            f"{(t.rationale or '—')[:120]} |"
        )
    return "\n".join(lines) + "\n"


def mechanism_weight(verdict: MechanismVerdict) -> float:
    """Weight for a falsification finding in the claims posterior."""
    return {"matches": 1.0, "ambiguous": 0.5, "contradicts": 0.0}[verdict]
