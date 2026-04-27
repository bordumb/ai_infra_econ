"""Tests for DuckDB store."""

from __future__ import annotations

from datetime import date

from ccaudit.data import store


def test_write_and_read_roundtrip(tmp_path) -> None:
    db_path = tmp_path / "audit.duckdb"
    db = store.open_db(db_path)
    try:
        store.write_records(
            series_name="grid.realized_load.dominion",
            source_id="dominion_irp",
            records=[
                {"region": "dominion", "period_end": date(2027, 6, 1).isoformat(), "load_gw": 12.5},
                {"region": "dominion", "period_end": date(2027, 9, 1).isoformat(), "load_gw": 13.2},
            ],
            db=db,
        )
        df = store.read_series("grid.realized_load.dominion", db)
        assert df.height == 2
        assert df.get_column("load_gw").to_list() == [12.5, 13.2]
    finally:
        db.close()


def test_read_series_unknown_returns_empty(tmp_path) -> None:
    db_path = tmp_path / "audit.duckdb"
    db = store.open_db(db_path)
    try:
        df = store.read_series("nonexistent.series", db)
        assert df.height == 0
    finally:
        db.close()
