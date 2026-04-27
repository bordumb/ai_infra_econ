"""Tests for real-format parsers (XLSX, PDF, EFTS, BLS, IMF SDMX)."""

from __future__ import annotations

import json
from io import BytesIO

import pytest

from ccaudit.data.parsers import (
    ParseContext,
    parse_bls,
    parse_grid_load,
    parse_imf_cdis,
    parse_nbim,
    parse_sec_form_d,
)


def _ctx(parser_name="x") -> ParseContext:
    return ParseContext(source_id="test", fetch_url="x", parser_name=parser_name)


def test_xlsx_grid_extraction() -> None:
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Year", "Summer Peak (MW)"])
    ws.append([2024, 152000])
    ws.append([2025, 158000])
    ws.append([2026, 165000])
    buf = BytesIO()
    wb.save(buf)
    out = parse_grid_load(buf.getvalue(), {"region": "pjm"}, _ctx("pjm_load_xlsx"))
    assert len(out) == 3
    assert out[0].load_gw == 152.0
    assert out[0].region == "pjm"


def test_pdf_grid_extraction_falls_through_when_no_table() -> None:
    fake_pdf = b"%PDF-1.4\n% empty pdf\n%%EOF\n"
    out = parse_grid_load(fake_pdf, {"region": "dominion"}, _ctx("dominion_irp_pdf"))
    assert out == []


def test_xlsx_nbim_extraction() -> None:
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Issuer", "Market Value (USD)", "Weight"])
    ws.append(["Microsoft Corp", 5_000_000_000, 1.5])
    ws.append(["Apple Inc", 4_800_000_000, 1.4])
    buf = BytesIO()
    wb.save(buf)
    out = parse_nbim(buf.getvalue(), {}, _ctx("nbim_annual_report"))
    assert len(out) == 2
    assert out[0].issuer_name == "Microsoft Corp"
    assert out[0].market_value_usd == 5_000_000_000
    assert 0.0 <= out[0].weight <= 1.0


def test_sec_form_d_efts_aggregation() -> None:
    payload = {
        "hits": {
            "hits": [
                {"_source": {"sic": "8000", "file_date": "2024-03-15"}},
                {"_source": {"sic": "8000", "file_date": "2024-06-01"}},
                {"_source": {"sic": "8011", "file_date": "2024-08-01"}},
                {"_source": {"sic": "8742", "file_date": "2025-01-10"}},
            ]
        }
    }
    out = parse_sec_form_d(json.dumps(payload).encode(), {}, _ctx("sec_form_d"))
    by = {(r.sector, r.year): r.deal_count for r in out}
    assert by[("healthcare_services", 2024)] == 3
    assert by[("consulting_services", 2025)] == 1


def test_bls_qcew_parses_real_shape() -> None:
    payload = {
        "Results": {
            "series": [
                {"seriesID": "ENU0000010", "data": [
                    {"year": "2024", "period": "Q01", "value": "1234567"},
                    {"year": "2024", "period": "Q02", "value": "1240000"},
                ]},
            ]
        }
    }
    out = parse_bls(json.dumps(payload).encode(), {}, _ctx("bls_qcew"))
    assert len(out) == 2
    payloads = [r.payload for r in out]
    assert any(p["value"] == 1234567.0 for p in payloads)


def test_imf_cdis_sdmx_parses_real_shape() -> None:
    payload = {
        "dataSets": [{"series": {"0:0:0": {"observations": {
            "0": [12345.0], "1": [13000.0],
        }}}}],
        "structure": {"dimensions": {"observation": [
            {"id": "TIME_PERIOD", "values": [{"id": "2023"}, {"id": "2024"}]}
        ]}},
    }
    out = parse_imf_cdis(json.dumps(payload).encode(), {"jurisdiction_id": "us"}, _ctx("imf_cdis_sdmx"))
    assert len(out) == 2
    assert out[0].jurisdiction == "us"
    assert out[0].flow_usd == 12345.0 * 1e6
