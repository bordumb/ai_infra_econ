"""Pydantic schemas for ingested data records.

Schemas only — no behavior. Provenance fields are *required* on every record
type so the pipeline cannot silently drop attribution.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class _Record(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    source_id: str
    fetch_url: str
    fetched_at: datetime
    parser_name: str
    parser_version: str
    content_hash: str = Field(min_length=8)


class CapexRecord(_Record):
    entity_id: str
    entity_tags: list[str] = Field(default_factory=list)
    period_end: date
    period_kind: Literal["fiscal_quarter", "fiscal_half", "fiscal_year"]
    capex: float  # in entity reporting currency
    capex_usd: float | None = None
    qoq_pct_change: float | None = None
    yoy_pct_change: float | None = None
    framing: Literal["growth", "discipline", "efficiency", "unknown"] = "unknown"
    announced_at: date | None = None
    filing_type: str


class HoldingsSnapshot(_Record):
    fund_id: str
    as_of: date
    issuer_id: str
    issuer_name: str
    market_value_usd: float
    weight: float = Field(ge=0.0, le=1.0)
    benchmark_weight: float | None = None


class PensionUnderweightAnnouncement(_Record):
    fund_id: str
    fund_tags: list[str] = Field(default_factory=list)
    date: date
    framing: str
    underweight_bps: float
    notes: str | None = None


class LicensureCount(_Record):
    body_id: str
    profession: str
    date: date
    issuances: int
    requirement_change: Literal["unchanged", "tightened", "loosened", "relaxed"] = (
        "unchanged"
    )


class CredentialingRuleChange(_Record):
    body_id: str
    date: date
    direction: Literal["tighten", "loosen"]
    domain: str
    summary: str


class FDIFlow(_Record):
    jurisdiction: str
    period_end: date
    flow_usd: float
    sector: str | None = None
    ai_attribution_share: float | None = Field(default=None, ge=0.0, le=1.0)


class InterconnectionQueueState(_Record):
    region: str
    as_of: date
    queue_gw: float
    contracted_gw: float | None = None


class GridRealizedLoad(_Record):
    region: str
    period_end: date
    load_gw: float


class EquityMultiple(_Record):
    entity_id: str
    date: date
    forward_pe: float | None = None
    spot_price: float | None = None
    market_cap_usd: float | None = None


class HyperscalerCapexRevision(_Record):
    entity_id: str
    date: date
    delta_pct: float
    framing: Literal["growth", "discipline", "efficiency", "unknown"]
    source_url: str


class PEDealCount(_Record):
    sector: str
    year: int
    deal_count: int
    deal_value_usd_b: float | None = None
    pooled_irr: float | None = None


class ReskillingOutcome(_Record):
    program: str
    date: date
    cohort_size: int
    transition_rate: float = Field(ge=0.0, le=1.0)
    measurement: Literal["measured", "self_reported"]


class PoliticalTargetingObservation(_Record):
    formation: str
    date: date
    target: Literal[
        "capital_regulation",
        "state_redistribution",
        "recognition_institution",
        "other",
    ]
    notes: str | None = None


class EarningsCallRecord(_Record):
    entity_id: str
    fiscal_quarter: str
    transcript_url: str
    transcript_text: str
    speaker_section: str | None = None


class EarningsCallFramingRecord(_Record):
    entity_id: str
    fiscal_quarter: str
    framing: Literal["growth", "discipline", "efficiency", "unknown"]
    confidence: float = Field(ge=0.0, le=1.0)
    supporting_quotes: list[str] = Field(default_factory=list)
    classifier_model: str = "claude-opus-4-7"


class GenericRecord(_Record):
    """Catch-all for manual-seed sources that don't have a dedicated schema."""

    payload: dict = Field(default_factory=dict)


SCHEMA_REGISTRY: dict[str, type[_Record]] = {
    "CapexRecord": CapexRecord,
    "HoldingsSnapshot": HoldingsSnapshot,
    "PensionUnderweightAnnouncement": PensionUnderweightAnnouncement,
    "LicensureCount": LicensureCount,
    "CredentialingRuleChange": CredentialingRuleChange,
    "FDIFlow": FDIFlow,
    "InterconnectionQueueState": InterconnectionQueueState,
    "GridRealizedLoad": GridRealizedLoad,
    "EquityMultiple": EquityMultiple,
    "HyperscalerCapexRevision": HyperscalerCapexRevision,
    "PEDealCount": PEDealCount,
    "ReskillingOutcome": ReskillingOutcome,
    "PoliticalTargetingObservation": PoliticalTargetingObservation,
    "EarningsCallRecord": EarningsCallRecord,
    "EarningsCallFramingRecord": EarningsCallFramingRecord,
    "GenericRecord": GenericRecord,
}


def get_schema(name: str) -> type[_Record]:
    if name not in SCHEMA_REGISTRY:
        raise KeyError(f"unknown schema {name!r}; registered: {sorted(SCHEMA_REGISTRY)}")
    return SCHEMA_REGISTRY[name]
