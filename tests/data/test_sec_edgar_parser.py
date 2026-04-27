"""Tests for the real SEC EDGAR Company Concept parser."""

from __future__ import annotations

import json

import pytest

from ccaudit.data.parsers import ParseContext, parse_sec_edgar_capex


def _payload() -> bytes:
    """Microsoft-shaped payload using standalone-3-month facts."""
    return json.dumps(
        {
            "cik": 789019,
            "entityName": "MICROSOFT CORP",
            "units": {
                "USD": [
                    # Two restatements of the same standalone-quarter — latest filed wins.
                    {
                        "start": "2024-07-01",
                        "end": "2024-09-30",
                        "val": 22000000000,
                        "accn": "0000000-1",
                        "fy": 2025, "fp": "Q1", "form": "10-Q",
                        "filed": "2024-10-30",
                    },
                    {
                        "start": "2024-07-01",
                        "end": "2024-09-30",
                        "val": 22500000000,  # restated upward
                        "accn": "0000000-2",
                        "fy": 2025, "fp": "Q1", "form": "10-Q",
                        "filed": "2024-12-15",
                    },
                    {
                        "start": "2024-10-01",
                        "end": "2024-12-31",
                        "val": 25000000000,
                        "accn": "0000000-3",
                        "fy": 2025, "fp": "Q2", "form": "10-Q",
                        "filed": "2025-01-30",
                    },
                    {
                        "start": "2025-01-01",
                        "end": "2025-03-31",
                        "val": 22000000000,
                        "accn": "0000000-4",
                        "fy": 2025, "fp": "Q3", "form": "10-Q",
                        "filed": "2025-04-30",
                    },
                    # 10-K full year (should land in annual bucket).
                    {
                        "start": "2024-07-01",
                        "end": "2025-06-30",
                        "val": 95000000000,
                        "accn": "0000000-5",
                        "fy": 2025, "fp": "FY", "form": "10-K",
                        "filed": "2025-07-30",
                    },
                    # 8-K fact (filtered).
                    {
                        "start": "2025-04-15",
                        "end": "2025-04-15",
                        "val": 1000000,
                        "form": "8-K",
                        "filed": "2025-04-16",
                    },
                ]
            },
        }
    ).encode("utf-8")


def _ytd_payload() -> bytes:
    """Alphabet-shaped payload using YTD-cumulative cash-flow facts."""
    return json.dumps(
        {
            "cik": 1652044,
            "entityName": "ALPHABET INC",
            "units": {
                "USD": [
                    # Q1 2025 YTD = 17.2B
                    {"start": "2025-01-01", "end": "2025-03-31", "val": 17200000000,
                     "fy": 2025, "fp": "Q1", "form": "10-Q", "filed": "2025-04-29"},
                    # H1 2025 YTD = 17.2 + 22.4 = 39.6B
                    {"start": "2025-01-01", "end": "2025-06-30", "val": 39600000000,
                     "fy": 2025, "fp": "Q2", "form": "10-Q", "filed": "2025-07-23"},
                    # 9M 2025 YTD = 39.6 + 24.0 = 63.6B
                    {"start": "2025-01-01", "end": "2025-09-30", "val": 63600000000,
                     "fy": 2025, "fp": "Q3", "form": "10-Q", "filed": "2025-10-28"},
                ]
            },
        }
    ).encode("utf-8")


def _ctx() -> ParseContext:
    return ParseContext(
        source_id="sec_edgar",
        fetch_url="https://data.sec.gov/api/xbrl/companyconcept/CIK0000789019/us-gaap/PaymentsToAcquirePropertyPlantAndEquipment.json",
        parser_name="sec_edgar_capex",
    )


def test_parse_real_edgar_payload_dedupes_restatements() -> None:
    out = parse_sec_edgar_capex(
        _payload(),
        {"forms_keep": ["10-Q", "10-K"], "entity_id": "msft", "entity_tags": ["hyperscaler"]},
        _ctx(),
    )
    quarters = [r for r in out if r.period_kind == "fiscal_quarter"]
    annuals = [r for r in out if r.period_kind == "fiscal_year"]
    # three explicit standalone Q periods + one Q4 derived from the 10-K
    assert len(quarters) == 4
    assert len(annuals) == 1
    q1 = quarters[0]
    assert q1.capex == pytest.approx(22_500_000_000)  # restated upward
    assert q1.entity_id == "msft"
    assert "hyperscaler" in q1.entity_tags


def test_qoq_pct_change_computed_between_consecutive_quarters() -> None:
    out = parse_sec_edgar_capex(
        _payload(),
        {"forms_keep": ["10-Q"], "entity_id": "msft"},
        _ctx(),
    )
    quarters = [r for r in out if r.period_kind == "fiscal_quarter"]
    assert quarters[0].qoq_pct_change is None
    assert quarters[1].qoq_pct_change == pytest.approx((25e9 - 22.5e9) / 22.5e9)
    assert quarters[2].qoq_pct_change == pytest.approx(-0.12, abs=1e-3)


def test_ytd_cumulative_payload_derives_standalone_quarterly() -> None:
    out = parse_sec_edgar_capex(
        _ytd_payload(),
        {"forms_keep": ["10-Q"], "entity_id": "googl"},
        _ctx(),
    )
    # Three YTD facts → three derived standalone quarters: 17.2, 22.4, 24.0
    quarters = [r for r in out if r.period_kind == "fiscal_quarter"]
    assert len(quarters) == 3
    assert quarters[0].capex == pytest.approx(17.2e9)
    assert quarters[1].capex == pytest.approx(22.4e9, abs=1e6)
    assert quarters[2].capex == pytest.approx(24.0e9, abs=1e6)


def test_q4_derived_from_annual_when_q4_missing() -> None:
    """When 3 standalone Qs + 1 10-K annual exist, derive Q4 = FY − Σ(Q1..Q3)."""
    payload = json.dumps({
        "cik": 789019,
        "entityName": "MSFT",
        "units": {
            "USD": [
                {"start": "2024-07-01", "end": "2024-09-30", "val": 14_900_000_000,
                 "fy": 2025, "fp": "Q1", "form": "10-Q", "filed": "2024-10-30"},
                {"start": "2024-10-01", "end": "2024-12-31", "val": 15_800_000_000,
                 "fy": 2025, "fp": "Q2", "form": "10-Q", "filed": "2025-01-30"},
                {"start": "2025-01-01", "end": "2025-03-31", "val": 16_700_000_000,
                 "fy": 2025, "fp": "Q3", "form": "10-Q", "filed": "2025-04-30"},
                {"start": "2024-07-01", "end": "2025-06-30", "val": 70_000_000_000,
                 "fy": 2025, "fp": "FY", "form": "10-K", "filed": "2025-07-30"},
            ]
        },
    }).encode()
    out = parse_sec_edgar_capex(payload, {"forms_keep": ["10-Q", "10-K"], "entity_id": "msft"}, _ctx())
    quarters = [r for r in out if r.period_kind == "fiscal_quarter"]
    assert len(quarters) == 4
    q4 = quarters[-1]
    assert q4.period_end.isoformat() == "2025-06-30"
    expected_q4 = 70e9 - (14.9e9 + 15.8e9 + 16.7e9)
    assert abs(q4.capex - expected_q4) < 100


def test_skips_non_xbrl_payload() -> None:
    out = parse_sec_edgar_capex(b"<html>not xbrl</html>", {}, _ctx())
    assert out == []


def test_provenance_present_on_every_record() -> None:
    out = parse_sec_edgar_capex(
        _payload(),
        {"forms_keep": ["10-Q"], "entity_id": "msft"},
        _ctx(),
    )
    for r in out:
        assert r.source_id == "sec_edgar"
        assert r.parser_name == "sec_edgar_capex"
        assert len(r.content_hash) >= 8
        assert "data.sec.gov" in r.fetch_url
