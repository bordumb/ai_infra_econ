"""Tests for read-time dedup + compact_series."""

from __future__ import annotations

import time
from datetime import date

from ccaudit.data import store


def test_natural_key_dedup_keeps_latest_fetched(tmp_path) -> None:
    db = store.open_db(tmp_path / "x.duckdb")
    try:
        store.write_records(
            series_name="ts",
            source_id="s1",
            records=[
                {"entity_id": "msft", "period_end": "2026-03-31", "value": 100},
                {"entity_id": "msft", "period_end": "2026-06-30", "value": 110},
            ],
            db=db,
        )
        time.sleep(0.01)
        store.write_records(
            series_name="ts",
            source_id="s1",
            records=[
                {"entity_id": "msft", "period_end": "2026-03-31", "value": 105},  # restated
            ],
            db=db,
        )
        # Without dedup → 3 rows
        df_all = store.read_series("ts", db)
        assert df_all.height == 3
        # With dedup on (entity_id, period_end) → 2 rows; restated value wins
        df_dedup = store.read_series("ts", db, natural_key=["entity_id", "period_end"])
        assert df_dedup.height == 2
        msft_q1 = df_dedup.filter(
            (df_dedup["entity_id"] == "msft") & (df_dedup["period_end"] == date(2026, 3, 31))
        )
        assert msft_q1.get_column("value")[0] == 105
    finally:
        db.close()


def test_compact_series_removes_superseded_rows(tmp_path) -> None:
    db = store.open_db(tmp_path / "x.duckdb")
    try:
        store.write_records(
            series_name="ts",
            source_id="s1",
            records=[{"entity_id": "msft", "period_end": "2026-03-31", "value": 100}],
            db=db,
        )
        time.sleep(0.01)
        store.write_records(
            series_name="ts",
            source_id="s1",
            records=[{"entity_id": "msft", "period_end": "2026-03-31", "value": 105}],
            db=db,
        )
        before = store.read_series("ts", db).height
        removed = store.compact_series(db, {"ts": ["entity_id", "period_end"]})
        after = store.read_series("ts", db).height
        assert removed["ts"] == 1
        assert before == 2
        assert after == 1
    finally:
        db.close()
