"""Tests for parser primitives."""

from __future__ import annotations

import json

from ccaudit.data import parsers


def test_parser_registry_populated() -> None:
    assert "sec_edgar_capex" in parsers.PARSER_REGISTRY
    assert "yahoo_equity_multiples" in parsers.PARSER_REGISTRY
    assert "imf_cdis" in parsers.PARSER_REGISTRY


def test_empty_bytes_yields_empty_list() -> None:
    ctx = parsers.ParseContext(
        source_id="sec_edgar", fetch_url="x", parser_name="sec_edgar_capex"
    )
    assert parsers.PARSER_REGISTRY["sec_edgar_capex"](b"", {}, ctx) == []


# Real-shaped EDGAR coverage lives in test_sec_edgar_parser.py.
