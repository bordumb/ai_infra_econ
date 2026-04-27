"""Tests for fiscal-to-calendar aggregation."""

from __future__ import annotations

from datetime import date

from ccaudit.data.aggregator import (
    aggregate_capex,
    fiscal_to_calendar_quarter,
)
from ccaudit.config import EntityConfig, ReportingConfig


def test_fiscal_to_calendar_quarter() -> None:
    assert fiscal_to_calendar_quarter(date(2025, 3, 31)) == (2025, 1)
    assert fiscal_to_calendar_quarter(date(2025, 6, 30)) == (2025, 2)
    assert fiscal_to_calendar_quarter(date(2025, 9, 30)) == (2025, 3)
    assert fiscal_to_calendar_quarter(date(2025, 12, 31)) == (2025, 4)


def _entity(eid, jurisdiction, tags, fy_end="12-31", currency="USD"):  # noqa: ANN001
    return EntityConfig(
        id=eid, name=eid, jurisdiction=jurisdiction, tags=tags,
        reporting=ReportingConfig(
            regime="sec_edgar", filings=["10-Q"],
            fiscal_year_end=fy_end, currency=currency,
        ),
    )


def test_aggregate_groups_by_jurisdiction() -> None:
    entities = [
        _entity("msft", "us", ["hyperscaler"]),
        _entity("googl", "us", ["hyperscaler"]),
        _entity("baba", "cn", ["chinese_big_tech"], fy_end="03-31", currency="CNY"),
    ]
    rows = [
        {"entity_id": "msft", "period_end": date(2025, 9, 30), "capex": 19_000_000_000, "period_kind": "fiscal_quarter"},
        {"entity_id": "googl", "period_end": date(2025, 9, 30), "capex": 24_000_000_000, "period_kind": "fiscal_quarter"},
        {"entity_id": "baba", "period_end": date(2025, 9, 30), "capex": 15_000_000_000, "period_kind": "fiscal_quarter"},
    ]
    out = aggregate_capex(rows, entities, group_by="jurisdiction", fx={("CNY", 2025, 3): 0.14})
    by_group = {(r.group_id, r.calendar_year, r.calendar_quarter): r for r in out}
    us_q3 = by_group[("us", 2025, 3)]
    cn_q3 = by_group[("cn", 2025, 3)]
    assert us_q3.capex_total_usd == 19e9 + 24e9
    assert us_q3.n_contributing == 2
    assert cn_q3.capex_total_usd == 15e9 * 0.14


def test_aggregate_handles_msft_fiscal_q4_in_calendar_q2() -> None:
    msft = _entity("msft", "us", ["hyperscaler"], fy_end="06-30")
    rows = [
        {"entity_id": "msft", "period_end": date(2025, 6, 30), "capex": 20_000_000_000, "period_kind": "fiscal_quarter"},
    ]
    out = aggregate_capex(rows, [msft], group_by="jurisdiction")
    assert out[0].calendar_quarter == 2
