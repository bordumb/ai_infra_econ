"""Configuration loading: typed Pydantic models for every YAML under ``config/``.

Configuration is the parameter surface of the codebase. The rest of the modules
consume typed config objects; YAML is parsed exactly once, here.

Example:
    >>> from pathlib import Path
    >>> cfg = load_config(Path("config"))
    >>> [e.id for e in cfg.entities[:2]]
    ['msft', 'baba']
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator


class _Frozen(BaseModel):
    """Base for read-only config models."""

    model_config = ConfigDict(frozen=True, extra="forbid")


# ---------------------------------------------------------------------------
# entities.yaml
# ---------------------------------------------------------------------------


class ListingConfig(_Frozen):
    exchange: str
    ticker: str


class ReportingConfig(_Frozen):
    regime: str
    filings: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    fiscal_year_end: str | None = None
    currency: str
    lag_days: int = 0


class EntityConfig(_Frozen):
    id: str
    name: str
    jurisdiction: str
    ticker: str | None = None
    cik: str | None = None  # SEC central index key for sec_edgar regime
    listings: list[ListingConfig] = Field(default_factory=list)
    reporting: ReportingConfig
    tags: list[str] = Field(default_factory=list)
    opacity_flag: bool = False


# ---------------------------------------------------------------------------
# pension_funds.yaml
# ---------------------------------------------------------------------------


class PensionReportingConfig(_Frozen):
    regime: str
    lag_months: int = 0
    url_pattern: str | None = None


class PensionFundConfig(_Frozen):
    id: str
    name: str
    jurisdiction: str
    aum_usd_b: float
    reporting: PensionReportingConfig
    passive_share: float = Field(ge=0.0, le=1.0)
    tags: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# jurisdictions.yaml
# ---------------------------------------------------------------------------


class JurisdictionConfig(_Frozen):
    id: str
    name: str
    region: str
    ai_fdi_exposure: Literal["low", "medium", "high", "very_high"] = "low"
    capital_account_openness: float = Field(ge=0.0, le=1.0)
    sudden_stop_fragility: Literal["low", "medium", "high"] = "low"
    fdi_data_source: str | None = None
    tags: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# credentialing_bodies.yaml
# ---------------------------------------------------------------------------


class CredentialingBodyConfig(_Frozen):
    id: str
    name: str
    jurisdiction: str
    profession: str
    cadence: Literal["annual", "biannual", "rolling"]
    rule_change_source: str | None = None
    issuance_source: str | None = None
    tags: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# grid_regions.yaml
# ---------------------------------------------------------------------------


class GridRegionConfig(_Frozen):
    id: str
    name: str
    jurisdiction: str
    capacity_auction_source: str | None = None
    interconnection_queue_source: str | None = None
    datacenter_load_forecast_source: str | None = None
    contracted_load_gw: float | None = None
    tags: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# political_indicators.yaml
# ---------------------------------------------------------------------------


class PoliticalIndicatorConfig(_Frozen):
    id: str
    name: str
    indicator_type: Literal[
        "university_governance",
        "professional_association_rule",
        "media_trust_polling",
        "election_platform",
    ]
    source: str
    cadence: Literal["weekly", "monthly", "quarterly", "annual", "ad_hoc"]
    tags: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# predictions.yaml
# ---------------------------------------------------------------------------


class PredictionWindow(_Frozen):
    start: date
    end: date

    @model_validator(mode="after")
    def _ordered(self) -> PredictionWindow:
        if self.end < self.start:
            raise ValueError("window end must be >= start")
        return self


class FalsificationConditionConfig(_Frozen):
    type: str
    predicate: str | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)
    conditions: list[FalsificationConditionConfig] = Field(default_factory=list)
    # Essay-stated baseline thresholds; ratchet uses as floor.
    essay_baseline: dict[str, Any] = Field(default_factory=dict)


FalsificationConditionConfig.model_rebuild()


class MechanismIndicators(_Frozen):
    positive: list[str] = Field(default_factory=list)
    negative: list[str] = Field(default_factory=list)


class PredictionConfig(_Frozen):
    id: str
    tier: int = Field(ge=1, le=3)
    confidence: float = Field(ge=0.0, le=1.0)
    text: str
    mechanism: str
    window: PredictionWindow
    falsification: FalsificationConditionConfig
    data_dependencies: list[str] = Field(default_factory=list)
    mechanism_indicators: MechanismIndicators = Field(default_factory=MechanismIndicators)


# ---------------------------------------------------------------------------
# apparatus_params.yaml
# ---------------------------------------------------------------------------


class ParameterRange(_Frozen):
    name: str
    low: float
    high: float
    log: bool = False
    points: int = 21


class ApparatusSweepConfig(_Frozen):
    apparatus: Literal["channel", "ecology", "coupling"]
    ranges: list[ParameterRange]
    fixed: dict[str, float] = Field(default_factory=dict)
    notes: str | None = None


class ApparatusParamsConfig(_Frozen):
    sweeps: list[ApparatusSweepConfig]
    candidate_ecology_models: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# prior_art.yaml
# ---------------------------------------------------------------------------


class NamedPriorConfig(_Frozen):
    id: str
    citation: str
    year: int
    claim_summary: str
    delta_against: list[str] = Field(default_factory=list)  # essay claim ids
    openalex_id: str | None = None  # short "W…" form; bypasses lookup if set
    arxiv_id: str | None = None
    semantic_scholar_id: str | None = None  # deprecated; unused since OpenAlex swap


class OriginalityClaimConfig(_Frozen):
    id: str
    label: str
    delta_summary: str
    priors: list[str] = Field(default_factory=list)


class PriorArtConfig(_Frozen):
    claims: list[OriginalityClaimConfig]
    priors: list[NamedPriorConfig]


# ---------------------------------------------------------------------------
# critique_passes.yaml
# ---------------------------------------------------------------------------


class CritiquePassConfig(_Frozen):
    id: str
    role: str
    instruction: str
    target_sections: list[str]
    model: str = "claude-opus-4-7"
    temperature: float = Field(default=0.3, ge=0.0, le=2.0)
    max_tokens: int = 4096
    template: str = "pass_template.md"


# ---------------------------------------------------------------------------
# data_sources.yaml
# ---------------------------------------------------------------------------


class SourceConfig(_Frozen):
    id: str
    series: list[str]
    parser: str
    cadence: Literal["daily", "weekly", "monthly", "quarterly", "annual", "ad_hoc"]
    # Source taxonomy:
    #   free    — no auth, public endpoint
    #   keyed   — free but requires API key (e.g., Semantic Scholar)
    #   manual  — no live endpoint; ingest reads from data/seeds/<id>/
    #   paid    — requires paid subscription (e.g., Pitchbook)
    #   hostile — counter-evidence sources (steelman against essay)
    tier: Literal["free", "keyed", "manual", "paid", "hostile"] = "free"
    url: str | None = None
    method: Literal["http_get", "http_post", "manual"] = "http_get"
    parser_spec: dict[str, Any] = Field(default_factory=dict)
    known_biases: list[str] = Field(default_factory=list)
    cost_tier: Literal["free", "metered", "paid"] = "free"
    auth_env: str | None = None
    tags: list[str] = Field(default_factory=list)
    bias: Literal["pro_essay", "neutral", "anti_essay", "conflicted"] = "neutral"
    # Per-entity / per-target fetch mode: when ``regime`` is set, ingest
    # enumerates targets via the registered enumerator for ``target_kind``.
    regime: str | None = None
    target_kind: Literal[
        "entity", "pension", "grid_region", "jurisdiction", "credentialing_body"
    ] = "entity"
    entity_url_template: str | None = None
    concepts: list[str] = Field(default_factory=list)
    headers: dict[str, str] = Field(default_factory=dict)
    user_agent_env: str | None = None
    # Read-time dedup natural key (per-source) — used by store.read_series.
    natural_key: list[str] = Field(default_factory=list)
    # Strict-mode threshold; rows below this counts as "partial".
    min_rows_expected: int = 0


# ---------------------------------------------------------------------------
# Top-level
# ---------------------------------------------------------------------------


class AppConfig(_Frozen):
    entities: list[EntityConfig]
    pension_funds: list[PensionFundConfig]
    jurisdictions: list[JurisdictionConfig]
    credentialing_bodies: list[CredentialingBodyConfig]
    grid_regions: list[GridRegionConfig]
    political_indicators: list[PoliticalIndicatorConfig]
    predictions: list[PredictionConfig]
    apparatus_params: ApparatusParamsConfig
    prior_art: PriorArtConfig
    critique_passes: list[CritiquePassConfig]
    data_sources: list[SourceConfig]

    @model_validator(mode="after")
    def _cross_references(self) -> AppConfig:
        entity_ids = {e.id for e in self.entities}
        source_ids = {s.id for s in self.data_sources}
        series_ids = {series for s in self.data_sources for series in s.series}
        for pred in self.predictions:
            for dep in pred.data_dependencies:
                if dep not in series_ids:
                    raise ValueError(
                        f"prediction {pred.id} depends on series {dep!r} "
                        f"not declared in data_sources.yaml"
                    )
            _check_entity_refs(pred.falsification, entity_ids, pred.id)
        prior_claim_ids = {c.id for c in self.prior_art.claims}
        prior_ids = {p.id for p in self.prior_art.priors}
        for claim in self.prior_art.claims:
            for prior_id in claim.priors:
                if prior_id not in prior_ids:
                    raise ValueError(
                        f"originality claim {claim.id} references unknown prior {prior_id!r}"
                    )
        for prior in self.prior_art.priors:
            for claim_id in prior.delta_against:
                if claim_id not in prior_claim_ids:
                    raise ValueError(
                        f"prior {prior.id} delta_against unknown claim {claim_id!r}"
                    )
        if not source_ids:
            raise ValueError("no data sources declared")
        return self


def _check_entity_refs(
    cond: FalsificationConditionConfig,
    entity_ids: set[str],
    prediction_id: str,
) -> None:
    explicit = cond.parameters.get("entity_ids")
    if isinstance(explicit, list):
        for eid in explicit:
            if eid not in entity_ids:
                raise ValueError(
                    f"prediction {prediction_id} references unknown entity {eid!r}"
                )
    for sub in cond.conditions:
        _check_entity_refs(sub, entity_ids, prediction_id)


_FILE_SCHEMA: Mapping[str, tuple[type[BaseModel], str | None]] = {
    "entities.yaml": (EntityConfig, "entities"),
    "pension_funds.yaml": (PensionFundConfig, "pension_funds"),
    "jurisdictions.yaml": (JurisdictionConfig, "jurisdictions"),
    "credentialing_bodies.yaml": (CredentialingBodyConfig, "credentialing_bodies"),
    "grid_regions.yaml": (GridRegionConfig, "grid_regions"),
    "political_indicators.yaml": (PoliticalIndicatorConfig, "political_indicators"),
    "predictions.yaml": (PredictionConfig, "predictions"),
    "critique_passes.yaml": (CritiquePassConfig, "critique_passes"),
    "data_sources.yaml": (SourceConfig, "data_sources"),
}


def _read_yaml(path: Path) -> Any:
    if not path.exists():
        raise FileNotFoundError(f"missing config file: {path}")
    with path.open("rb") as fh:
        return yaml.safe_load(fh)


def load_config(config_dir: Path) -> AppConfig:
    """Load and validate the entire config directory into an AppConfig.

    Args:
        config_dir: Directory containing the YAML files described in pyproject.

    Returns:
        Fully validated AppConfig.

    Raises:
        FileNotFoundError: If any required config file is missing.
        ValidationError: If the YAML cannot be coerced to the schema.
        ValueError: If cross-references (entity ids, series names, etc.) fail.
    """
    payload: dict[str, Any] = {}
    for fname, (_model, top_key) in _FILE_SCHEMA.items():
        raw = _read_yaml(config_dir / fname)
        if not isinstance(raw, dict) or top_key not in raw:
            raise ValueError(f"{fname} must contain top-level key {top_key!r}")
        payload[top_key] = raw[top_key]

    apparatus_raw = _read_yaml(config_dir / "apparatus_params.yaml")
    payload["apparatus_params"] = apparatus_raw

    prior_raw = _read_yaml(config_dir / "prior_art.yaml")
    payload["prior_art"] = prior_raw

    return AppConfig.model_validate(payload)
