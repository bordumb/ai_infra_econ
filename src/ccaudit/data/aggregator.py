"""Fiscal-to-calendar quarterly aggregation.

Produces ``corporate_capex.aggregate.<group>`` series by:
  1. Mapping each per-entity standalone-Q row to its calendar (year, quarter)
     using the entity's fiscal_year_end string.
  2. Converting reporting-currency to USD via ``config/fx_rates.yaml``
     (defaults to 1.0 when missing).
  3. Summing within (group, calendar_year, calendar_quarter).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Literal

import yaml

from ccaudit.config import EntityConfig

GroupBy = Literal["jurisdiction", "tag"]


@dataclass(frozen=True)
class AggregateRow:
    group_id: str
    calendar_year: int
    calendar_quarter: int
    capex_total_usd: float
    contributing_entities: tuple[str, ...]
    n_contributing: int


def fiscal_to_calendar_quarter(period_end: date) -> tuple[int, int]:
    """Map any period_end to the calendar (year, quarter) it falls in."""
    q = (period_end.month - 1) // 3 + 1
    return period_end.year, q


def load_fx_rates(path: Path | None = None) -> dict[tuple[str, int, int], float]:
    """Load fx rates as {(currency, year, quarter) -> USD-per-1-unit}."""
    if path is None:
        path = Path("config/fx_rates.yaml")
    if not path.exists():
        return {}
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    out: dict[tuple[str, int, int], float] = {}
    for entry in raw.get("rates", []):
        out[(entry["currency"], int(entry["year"]), int(entry["quarter"]))] = float(
            entry["usd_per_unit"]
        )
    return out


def _convert_to_usd(
    val: float,
    currency: str,
    year: int,
    quarter: int,
    fx: dict[tuple[str, int, int], float],
) -> float:
    if currency.upper() == "USD":
        return val
    rate = fx.get((currency.upper(), year, quarter))
    if rate is None:
        # Fallback: most-recent rate for that currency.
        candidates = [
            (k, v) for k, v in fx.items()
            if k[0] == currency.upper() and (k[1], k[2]) <= (year, quarter)
        ]
        if candidates:
            rate = max(candidates, key=lambda x: (x[0][1], x[0][2]))[1]
        else:
            rate = 1.0  # honest fallback rather than fake conversion
    return val * rate


def aggregate_capex(
    capex_rows: Iterable[dict],
    entities: list[EntityConfig],
    *,
    group_by: GroupBy = "jurisdiction",
    fx: dict[tuple[str, int, int], float] | None = None,
    period_kind_filter: tuple[str, ...] = ("fiscal_quarter",),
) -> list[AggregateRow]:
    """Sum standalone-Q capex into per-(group, calendar-quarter) rows.

    Args:
        capex_rows: dicts with at least entity_id, period_end, capex (in
            entity's reporting currency), period_kind.
        entities: AppConfig.entities list.
        group_by: 'jurisdiction' (default; produces aggregate.<jurisdiction>)
            or 'tag' (produces aggregate.<tag>).
        fx: FX rate table.
        period_kind_filter: only include rows of these period_kinds.
    """
    if fx is None:
        fx = load_fx_rates()
    entity_lookup = {e.id: e for e in entities}

    by_bucket: dict[tuple[str, int, int], dict] = {}
    for row in capex_rows:
        kind = row.get("period_kind", "fiscal_quarter")
        if kind not in period_kind_filter:
            continue
        entity_id = row["entity_id"]
        entity = entity_lookup.get(entity_id)
        if entity is None:
            continue
        period_end = row["period_end"]
        if isinstance(period_end, str):
            period_end = datetime.fromisoformat(period_end.split("T")[0]).date()
        cy, cq = fiscal_to_calendar_quarter(period_end)
        currency = entity.reporting.currency
        usd = _convert_to_usd(float(row["capex"]), currency, cy, cq, fx)
        groups: list[str] = []
        if group_by == "jurisdiction":
            groups.append(entity.jurisdiction)
        elif group_by == "tag":
            groups.extend(entity.tags)
        for group in groups:
            key = (group, cy, cq)
            bucket = by_bucket.setdefault(
                key, {"sum": 0.0, "entities": []}
            )
            bucket["sum"] += usd
            if entity_id not in bucket["entities"]:
                bucket["entities"].append(entity_id)

    out: list[AggregateRow] = []
    for (group, cy, cq), bucket in sorted(by_bucket.items()):
        out.append(
            AggregateRow(
                group_id=group,
                calendar_year=cy,
                calendar_quarter=cq,
                capex_total_usd=bucket["sum"],
                contributing_entities=tuple(bucket["entities"]),
                n_contributing=len(bucket["entities"]),
            )
        )
    return out


def aggregates_to_records(
    rows: list[AggregateRow], series_name: str
) -> list[dict]:
    """Format aggregate rows for write_records."""
    return [
        {
            "group_id": r.group_id,
            "calendar_year": r.calendar_year,
            "calendar_quarter": r.calendar_quarter,
            "period_end": date(r.calendar_year, r.calendar_quarter * 3, 1).isoformat(),
            "capex_total_usd": r.capex_total_usd,
            "contributing_entities": list(r.contributing_entities),
            "n_contributing": r.n_contributing,
            "series_name": series_name,
        }
        for r in rows
    ]
