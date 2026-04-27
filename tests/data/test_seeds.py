"""Tests for seed subsystem."""

from __future__ import annotations

import asyncio
import json
from datetime import date, timedelta
from pathlib import Path

import pytest

from ccaudit.config import SourceConfig
from ccaudit.data import seeds, store
from ccaudit.data.parsers import ParseContext
from ccaudit.data.seeds import parse_generic_csv_seed


def _src(tmp_path, source_id, schema, cadence="quarterly"):  # noqa: ANN001
    return SourceConfig(
        id=source_id,
        series=[f"test.{source_id}"],
        parser="generic_csv_seed",
        cadence=cadence,
        tier="manual",
        method="manual",
        parser_spec={"schema": schema},
    )


def test_parse_generic_csv_seed_json(tmp_path) -> None:
    raw = json.dumps([
        {"entity_id": "msft", "date": "2025-01-15", "delta_pct": -0.05,
         "framing": "growth", "source_url": "https://x"}
    ]).encode()
    ctx = ParseContext(source_id="hpr", fetch_url="x", parser_name="generic_csv_seed")
    out = parse_generic_csv_seed(raw, {"schema": "HyperscalerCapexRevision"}, ctx)
    assert len(out) == 1
    assert out[0].entity_id == "msft"


def test_seed_age_and_staleness(tmp_path) -> None:
    src = _src(tmp_path, "test_src", "GenericRecord")
    seed_dir = tmp_path / "data/seeds/test_src"
    seed_dir.mkdir(parents=True)
    fresh = seed_dir / f"{date.today().isoformat()}.csv"
    fresh.write_text("entity_id\nmsft\n", encoding="utf-8")
    stale = seed_dir / f"{(date.today() - timedelta(days=400)).isoformat()}.csv"
    stale.write_text("entity_id\nmsft\n", encoding="utf-8")

    # Patch SEED_ROOT for the test
    import ccaudit.data.seeds as seeds_mod
    orig = seeds_mod.SEED_ROOT
    seeds_mod.SEED_ROOT = tmp_path / "data/seeds"
    try:
        latest = seeds_mod.latest_seed("test_src")
        assert latest is not None
        assert seeds_mod.is_stale(src, stale) is True
        assert seeds_mod.is_stale(src, fresh) is False
    finally:
        seeds_mod.SEED_ROOT = orig


def test_ingest_seeded_source_loads_into_store(tmp_path) -> None:
    import ccaudit.data.seeds as seeds_mod
    orig = seeds_mod.SEED_ROOT
    seeds_mod.SEED_ROOT = tmp_path / "data/seeds"
    seed_dir = seeds_mod.SEED_ROOT / "test_src"
    seed_dir.mkdir(parents=True)
    seed_path = seed_dir / f"{date.today().isoformat()}.json"
    seed_path.write_text(json.dumps([
        {"entity_id": "msft", "date": "2025-01-15", "delta_pct": -0.05,
         "framing": "growth", "source_url": "https://x"}
    ]), encoding="utf-8")
    src = SourceConfig(
        id="test_src",
        series=["test.test_src"],
        parser="generic_csv_seed",
        cadence="quarterly",
        tier="manual",
        method="manual",
        parser_spec={"schema": "HyperscalerCapexRevision"},
    )
    db = store.open_db(tmp_path / "x.duckdb")
    try:
        result = asyncio.run(seeds_mod.ingest_seeded_source(src, db=db))
        assert result.status == "complete"
        assert result.rows == 1
    finally:
        db.close()
        seeds_mod.SEED_ROOT = orig
