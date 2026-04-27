"""Generic ingestion functions. Side effects (HTTP, cache, DB) are passed in.

Source-specific behavior lives in ``data_sources.yaml`` + parser registry.
There is no per-source code path here — sources that fetch one URL look the
same as sources that fetch one URL per matching entity (the ``regime``
mechanism enumerates per-entity targets).
"""

from __future__ import annotations

import asyncio
import os
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any, Literal

import httpx

from ccaudit.config import AppConfig, EntityConfig, SourceConfig
from ccaudit.data import store
from ccaudit.data.parsers import (
    ParseContext,
    PARSER_REGISTRY,
    get_parser,
)
from ccaudit.data.schema import _Record


@dataclass(frozen=True)
class FetchTarget:
    """One HTTP fetch unit. A source may produce many targets (per entity)."""

    url: str
    headers: dict[str, str] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class RawFetchResult:
    source_id: str
    url: str
    status_code: int
    body: bytes
    metadata: dict[str, Any] = field(default_factory=dict)
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None and 200 <= self.status_code < 300


@dataclass(frozen=True)
class IngestionResult:
    source_id: str
    status: Literal[
        "complete",
        "partial",
        "skipped_no_creds",
        "skipped_manual",
        "unavailable",
        "error",
    ]
    rows: int
    series_written: list[str]
    targets_attempted: int = 0
    targets_succeeded: int = 0
    error: str | None = None
    skip_reason: str | None = None


SourceFilter = Callable[[SourceConfig], bool]


def probe_credentials(source: SourceConfig) -> tuple[bool, str | None]:
    """Return (ready, reason). Manual-tier returns False immediately."""
    if source.tier == "manual":
        return False, "tier=manual; use data/seeds/<id>/"
    if source.auth_env and not os.environ.get(source.auth_env):
        return False, f"env var {source.auth_env} not set"
    return True, None


def enumerate_targets(source: SourceConfig, config: AppConfig) -> list[FetchTarget]:
    """Translate a source spec into the concrete URL fetches to perform.

    Single-URL sources return one target. Per-target sources (``regime`` set)
    dispatch on ``source.target_kind`` over the enumerator registry.
    """
    headers = _resolve_headers(source)
    if source.regime:
        if not source.entity_url_template:
            raise ValueError(
                f"source {source.id!r}: regime is set but entity_url_template is missing"
            )
        kind = source.target_kind
        enumerator = ENUMERATORS.get(kind)
        if enumerator is None:
            raise ValueError(
                f"source {source.id!r}: unknown target_kind {kind!r}; "
                f"registered: {sorted(ENUMERATORS)}"
            )
        return enumerator(source, config, headers)
    if source.url is None:
        return []
    return [FetchTarget(url=source.url, headers=headers, metadata={})]


def _format_target(
    template: str,
    placeholders: dict[str, str],
    headers: dict[str, str],
    metadata: dict[str, Any],
    source_id: str,
) -> FetchTarget:
    try:
        url = template.format(**placeholders)
    except KeyError as e:
        raise ValueError(
            f"source {source_id!r}: template references unknown placeholder {e!s}"
        ) from e
    return FetchTarget(url=url, headers=headers, metadata=metadata)


def _enum_entity(
    source: SourceConfig, config: AppConfig, headers: dict[str, str]
) -> list[FetchTarget]:
    concepts = source.concepts or [""]
    out: list[FetchTarget] = []
    for entity in config.entities:
        # Yahoo / equity sources match by ticker presence, not regime
        # equality (entities use SEC regimes for filings, not equity).
        if source.regime == "yahoo_equity":
            if not entity.ticker:
                continue
        elif entity.reporting.regime != source.regime:
            continue
        for concept in concepts:
            placeholders = _entity_placeholders(entity, concept)
            metadata = {
                "entity_id": entity.id,
                "entity_tags": list(entity.tags),
                "concept": concept,
            }
            out.append(
                _format_target(
                    source.entity_url_template or "", placeholders, headers,
                    metadata, source.id,
                )
            )
    return out


def _enum_pension(
    source: SourceConfig, config: AppConfig, headers: dict[str, str]
) -> list[FetchTarget]:
    out: list[FetchTarget] = []
    for fund in config.pension_funds:
        # Pension funds don't carry a `regime` field today; match by tag for
        # now (e.g., source.regime == 'nbim_quarterly' matches fund.id == 'nbim').
        if source.regime != fund.id and source.regime not in fund.tags:
            continue
        placeholders = {
            "fund_id": fund.id,
            "jurisdiction_id": fund.jurisdiction,
        }
        metadata = {"fund_id": fund.id, "fund_tags": list(fund.tags)}
        out.append(
            _format_target(
                source.entity_url_template or "", placeholders, headers,
                metadata, source.id,
            )
        )
    return out


def _enum_grid_region(
    source: SourceConfig, config: AppConfig, headers: dict[str, str]
) -> list[FetchTarget]:
    out: list[FetchTarget] = []
    for region in config.grid_regions:
        if source.regime != region.id and source.regime not in region.tags:
            continue
        placeholders = {
            "region_id": region.id,
            "jurisdiction_id": region.jurisdiction,
        }
        metadata = {"region_id": region.id, "region_tags": list(region.tags)}
        out.append(
            _format_target(
                source.entity_url_template or "", placeholders, headers,
                metadata, source.id,
            )
        )
    return out


def _enum_jurisdiction(
    source: SourceConfig, config: AppConfig, headers: dict[str, str]
) -> list[FetchTarget]:
    out: list[FetchTarget] = []
    for j in config.jurisdictions:
        if source.regime not in j.tags and source.regime != j.id:
            # Fallback: include all if no specific match — IMF CDIS pulls per-jurisdiction
            if source.regime != "imf_cdis":
                continue
        placeholders = {
            "jurisdiction_id": j.id,
            "region_id": j.region,
        }
        metadata = {"jurisdiction_id": j.id, "jurisdiction_tags": list(j.tags)}
        out.append(
            _format_target(
                source.entity_url_template or "", placeholders, headers,
                metadata, source.id,
            )
        )
    return out


def _enum_credentialing(
    source: SourceConfig, config: AppConfig, headers: dict[str, str]
) -> list[FetchTarget]:
    out: list[FetchTarget] = []
    for body in config.credentialing_bodies:
        if source.regime not in body.tags and source.regime != body.id:
            continue
        placeholders = {"body_id": body.id, "jurisdiction_id": body.jurisdiction}
        metadata = {"body_id": body.id}
        out.append(
            _format_target(
                source.entity_url_template or "", placeholders, headers,
                metadata, source.id,
            )
        )
    return out


ENUMERATORS = {
    "entity": _enum_entity,
    "pension": _enum_pension,
    "grid_region": _enum_grid_region,
    "jurisdiction": _enum_jurisdiction,
    "credentialing_body": _enum_credentialing,
}


def _entity_placeholders(entity: EntityConfig, concept: str) -> dict[str, str]:
    cik = entity.cik or ""
    return {
        "entity_id": entity.id,
        "ticker": (entity.ticker or "").upper(),
        "cik": cik.zfill(10) if cik else "",
        "concept": concept,
    }


def _resolve_headers(source: SourceConfig) -> dict[str, str]:
    headers = dict(source.headers)
    if source.user_agent_env:
        ua = os.environ.get(source.user_agent_env)
        if ua:
            headers["User-Agent"] = ua
        elif "User-Agent" not in headers:
            # SEC requires a real User-Agent; provide a sane default rather than
            # silently 403'ing. Users should override via env for production.
            headers["User-Agent"] = (
                "ccaudit-research/0.1 (set SEC_USER_AGENT env to your contact)"
            )
    if source.auth_env and (token := os.environ.get(source.auth_env)):
        headers["Authorization"] = f"Bearer {token}"
    return headers


async def fetch_target(
    source: SourceConfig,
    target: FetchTarget,
    *,
    http: httpx.AsyncClient,
    timeout: float = 30.0,
) -> RawFetchResult:
    """Fetch one target. Manual sources return empty body."""
    if source.method == "manual":
        return RawFetchResult(
            source_id=source.id,
            url=target.url,
            status_code=0,
            body=b"",
            metadata=target.metadata,
        )
    try:
        if source.method == "http_post":
            resp = await http.post(target.url, headers=target.headers, timeout=timeout)
        else:
            resp = await http.get(target.url, headers=target.headers, timeout=timeout)
        return RawFetchResult(
            source_id=source.id,
            url=str(resp.request.url),
            status_code=resp.status_code,
            body=resp.content,
            metadata=target.metadata,
        )
    except (httpx.HTTPError, OSError) as e:
        return RawFetchResult(
            source_id=source.id,
            url=target.url,
            status_code=0,
            body=b"",
            metadata=target.metadata,
            error=str(e),
        )


def parse_raw(
    raw: RawFetchResult,
    source: SourceConfig,
) -> list[_Record]:
    if raw.body == b"":
        return []
    parser = get_parser(source.parser)
    ctx = ParseContext(
        source_id=source.id,
        fetch_url=raw.url,
        parser_name=source.parser,
    )
    spec = {**dict(source.parser_spec), **raw.metadata}
    return parser(raw.body, spec, ctx)


async def ingest_source(
    source: SourceConfig,
    config: AppConfig,
    *,
    db: object,
    http: httpx.AsyncClient,
) -> IngestionResult:
    # Credential / tier gate first. Manual + hostile both go through the
    # seed loader (hostile sources are also curated CSVs).
    if source.tier in ("manual", "hostile"):
        try:
            from ccaudit.data import seeds
            return await seeds.ingest_seeded_source(source, db=db)
        except (ImportError, AttributeError):
            return IngestionResult(
                source_id=source.id,
                status="skipped_manual",
                rows=0,
                series_written=[],
                skip_reason=f"tier={source.tier}; no seed available yet",
            )
    ready, reason = probe_credentials(source)
    if not ready:
        return IngestionResult(
            source_id=source.id,
            status="skipped_no_creds",
            rows=0,
            series_written=[],
            skip_reason=reason,
        )

    targets = enumerate_targets(source, config)
    if not targets:
        return IngestionResult(
            source_id=source.id,
            status="unavailable",
            rows=0,
            series_written=[],
            targets_attempted=0,
            targets_succeeded=0,
            error="no targets",
        )

    raws = await asyncio.gather(*[fetch_target(source, t, http=http) for t in targets])
    succeeded = sum(1 for r in raws if r.ok)
    all_records: list[_Record] = []
    parse_errors: list[str] = []
    for r in raws:
        try:
            all_records.extend(parse_raw(r, source))
        except Exception as e:  # noqa: BLE001
            parse_errors.append(f"{r.url}: {e}")

    if not all_records:
        status: Literal["complete", "partial", "unavailable", "error"] = (
            "error" if parse_errors else "unavailable"
        )
        return IngestionResult(
            source_id=source.id,
            status=status,
            rows=0,
            series_written=[],
            targets_attempted=len(targets),
            targets_succeeded=succeeded,
            error="; ".join(parse_errors) or None,
        )

    written: list[str] = []
    rows_total = 0
    payload = [r.model_dump(mode="json") for r in all_records]
    for series_name in source.series:
        result = store.write_records(
            series_name=series_name,
            source_id=source.id,
            records=payload,
            db=db,  # type: ignore[arg-type]
        )
        written.append(series_name)
        rows_total += result.rows_written

    status_resolved: Literal["complete", "partial"] = (
        "complete" if succeeded == len(targets) else "partial"
    )
    return IngestionResult(
        source_id=source.id,
        status=status_resolved,
        rows=rows_total,
        series_written=written,
        targets_attempted=len(targets),
        targets_succeeded=succeeded,
        error="; ".join(parse_errors) or None,
    )


async def ingest_all(
    config: AppConfig,
    *,
    db: object,
    http: httpx.AsyncClient | None = None,
    filter_fn: SourceFilter | None = None,
) -> dict[str, IngestionResult]:
    """Ingest sources concurrently, optionally filtered."""
    sources: Iterable[SourceConfig] = config.data_sources
    if filter_fn is not None:
        sources = [s for s in sources if filter_fn(s)]
    sources = list(sources)
    if not sources:
        return {}

    own_client = http is None
    client = http or httpx.AsyncClient(follow_redirects=True)
    try:
        tasks = [ingest_source(s, config, db=db, http=client) for s in sources]
        results = await asyncio.gather(*tasks)
    finally:
        if own_client:
            await client.aclose()
    return {r.source_id: r for r in results}


def ensure_parsers_loaded() -> None:
    """Force-import parsers so the registry is populated."""
    assert PARSER_REGISTRY
