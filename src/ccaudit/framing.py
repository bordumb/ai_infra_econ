"""Earnings-call framing extraction (fn-3.6).

Two-stage pipeline:
  1. Transcript ingestion (manual-seeded under
     data/seeds/earnings_call_transcripts/)
  2. LLM-classified framing → EarningsCallFramingRecord

The two stages are deliberately separate so the curator who supplies the
transcript is not the same actor classifying its framing — guards against
confirmation-bias seeding.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Literal

from ccaudit.adversarial.llm import LLMClient
from ccaudit.data.schema import EarningsCallFramingRecord


FRAMING_LITERAL = Literal["growth", "discipline", "efficiency", "unknown"]


def _build_rubric_prompt(transcript: str, *, skeptic: bool = False) -> tuple[str, str]:
    if skeptic:
        system = (
            "You are a skeptical analyst classifying an earnings-call transcript. "
            "You PREFER the 'growth' interpretation when the evidence is ambiguous. "
            "Return JSON only."
        )
    else:
        system = (
            "You are an analyst classifying the framing of capital-expenditure "
            "discussion in an earnings-call transcript. Return JSON only with "
            "keys: framing (growth|discipline|efficiency|unknown), confidence "
            "(0..1), supporting_quotes (string list)."
        )
    user = (
        "RUBRIC:\n"
        " - growth: capex described as investment to capture demand / build capability\n"
        " - discipline: capex described as restrained / responsibly managed / NPV-validated\n"
        " - efficiency: capex described as cost-rationalization / right-sizing / efficiency-gain\n"
        " - unknown: genuinely ambiguous or insufficient signal\n\n"
        f"TRANSCRIPT:\n{transcript}\n\n"
        "Return JSON only."
    )
    return system, user


@dataclass(frozen=True)
class FramingClassification:
    framing: str
    confidence: float
    supporting_quotes: list[str]


def _parse_framing_response(text: str) -> FramingClassification:
    m = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not m:
        return FramingClassification("unknown", 0.0, [])
    try:
        payload = json.loads(m.group(0))
    except (ValueError, TypeError):
        return FramingClassification("unknown", 0.0, [])
    framing = payload.get("framing", "unknown")
    if framing not in {"growth", "discipline", "efficiency", "unknown"}:
        framing = "unknown"
    return FramingClassification(
        framing=framing,
        confidence=float(payload.get("confidence", 0.0)),
        supporting_quotes=list(payload.get("supporting_quotes", [])),
    )


async def classify_framing(
    transcript_record: dict,
    llm: LLMClient,
    *,
    model: str = "claude-opus-4-7",
    skeptic: bool = False,
) -> EarningsCallFramingRecord:
    system, user = _build_rubric_prompt(transcript_record["transcript_text"], skeptic=skeptic)
    resp = await llm.complete(model=model, system=system, user=user, max_tokens=1024, temperature=0.1)
    cls = _parse_framing_response(resp.text)
    return EarningsCallFramingRecord(
        entity_id=transcript_record["entity_id"],
        fiscal_quarter=transcript_record["fiscal_quarter"],
        framing=cls.framing,  # type: ignore[arg-type]
        confidence=cls.confidence,
        supporting_quotes=cls.supporting_quotes,
        classifier_model=resp.model,
        source_id="framing_classifier",
        fetch_url=transcript_record.get("transcript_url", ""),
        fetched_at=datetime.now(timezone.utc),
        parser_name="framing_classifier",
        parser_version="0.1.0",
        content_hash=str(hash(transcript_record["transcript_text"]))[:16].zfill(8),
    )


def disagreement(
    primary: EarningsCallFramingRecord,
    skeptic: EarningsCallFramingRecord,
) -> bool:
    return primary.framing != skeptic.framing
