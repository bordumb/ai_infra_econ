"""DuckDB-backed storage. Connection is passed in; functions are pure given it."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import polars as pl

from ccaudit.config import PredictionConfig
from ccaudit.predictions.models import EvidenceBundle, EvidenceSeries


@dataclass(frozen=True)
class WriteResult:
    table: str
    rows_written: int


def open_db(path: Path | str) -> duckdb.DuckDBPyConnection:
    """Open a DuckDB connection. Caller is responsible for closing."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(p))


def ensure_series_table(db: duckdb.DuckDBPyConnection) -> None:
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS series_records (
            series_name TEXT NOT NULL,
            source_id TEXT NOT NULL,
            fetched_at TIMESTAMP NOT NULL,
            payload JSON NOT NULL
        );
        CREATE INDEX IF NOT EXISTS series_records_name_idx
            ON series_records(series_name);
        """
    )


def write_records(
    series_name: str,
    source_id: str,
    records: Iterable[dict[str, object]],
    db: duckdb.DuckDBPyConnection,
) -> WriteResult:
    ensure_series_table(db)
    rows = list(records)
    if not rows:
        return WriteResult(table=series_name, rows_written=0)
    fetched = datetime.now(timezone.utc)
    db.executemany(
        "INSERT INTO series_records (series_name, source_id, fetched_at, payload) "
        "VALUES (?, ?, ?, ?)",
        [
            (series_name, source_id, fetched, _json_dumps(r))
            for r in rows
        ],
    )
    return WriteResult(table=series_name, rows_written=len(rows))


_DATE_COLUMNS: frozenset[str] = frozenset(
    {
        "date",
        "period_end",
        "as_of",
        "announced_at",
        "fetched_at",
    }
)


def read_series(
    series_name: str,
    db: duckdb.DuckDBPyConnection,
    *,
    natural_key: list[str] | None = None,
) -> pl.DataFrame:
    """Read a series. When ``natural_key`` is given, dedupe so each
    natural-key tuple keeps only the row with the most recent row-level
    ``fetched_at`` (the SQL column, not a payload field)."""
    ensure_series_table(db)
    rel = db.execute(
        "SELECT fetched_at, payload FROM series_records "
        "WHERE series_name = ? ORDER BY fetched_at",
        [series_name],
    )
    rows = rel.fetchall()
    if not rows:
        return pl.DataFrame()
    payloads = []
    for fetched_at, payload in rows:
        d = _json_loads(payload)
        # Unpack GenericRecord.payload sub-dict into top-level keys so
        # downstream predicates can access fields by column name.
        if isinstance(d.get("payload"), dict):
            sub = d.pop("payload")
            for k, v in sub.items():
                d.setdefault(k, v)
        d["_row_fetched_at"] = fetched_at.isoformat() if hasattr(fetched_at, "isoformat") else str(fetched_at)
        payloads.append(d)
    df = pl.from_dicts(payloads)
    df = _coerce_date_columns(df)
    # Coerce _row_fetched_at to datetime for sorting.
    if "_row_fetched_at" in df.columns:
        df = df.with_columns(
            pl.col("_row_fetched_at").str.to_datetime(strict=False).alias("_row_fetched_at_ts")
        )
    if natural_key:
        valid = [k for k in natural_key if k in df.columns]
        if valid and "_row_fetched_at_ts" in df.columns:
            df = df.sort("_row_fetched_at_ts").group_by(valid, maintain_order=True).last()
    if "_row_fetched_at_ts" in df.columns:
        df = df.drop("_row_fetched_at_ts")
    if "_row_fetched_at" in df.columns:
        df = df.drop("_row_fetched_at")
    return df


def compact_series(
    db: duckdb.DuckDBPyConnection,
    natural_keys_by_series: dict[str, list[str]],
) -> dict[str, int]:
    """Physically collapse superseded rows. Returns rows-removed per series."""
    ensure_series_table(db)
    removed: dict[str, int] = {}
    for series, key in natural_keys_by_series.items():
        before = read_series(series, db)
        after = read_series(series, db, natural_key=key)
        n = max(before.height - after.height, 0)
        if n > 0:
            db.execute("DELETE FROM series_records WHERE series_name = ?", [series])
            now = datetime.now(timezone.utc)
            db.executemany(
                "INSERT INTO series_records (series_name, source_id, fetched_at, payload) "
                "VALUES (?, ?, ?, ?)",
                [
                    (series, "compacted", now, _json_dumps(d))
                    for d in after.to_dicts()
                ],
            )
        removed[series] = n
    return removed


def _coerce_date_columns(df: pl.DataFrame) -> pl.DataFrame:
    """Coerce ISO-string columns that look like dates into pl.Date."""
    if df.is_empty():
        return df
    out = df
    for col in df.columns:
        if col not in _DATE_COLUMNS:
            continue
        if df.schema[col] == pl.Utf8:
            try:
                out = out.with_columns(
                    pl.col(col).str.to_date(strict=False, format=None).alias(col)
                )
            except (pl.exceptions.PolarsError, ValueError):
                pass
    return out


def build_evidence_bundle(
    prediction: PredictionConfig,
    db: duckdb.DuckDBPyConnection,
    *,
    config=None,
) -> EvidenceBundle:
    """Build evidence bundle for a prediction.

    When ``config`` is supplied, applies per-source ``natural_key`` to dedupe
    series at read time. Without it, dedup is skipped (test convenience).
    """
    natural_keys: dict[str, list[str]] = {}
    if config is not None:
        for s in config.data_sources:
            for series in s.series:
                if s.natural_key:
                    natural_keys.setdefault(series, s.natural_key)
    series_dict: dict[str, EvidenceSeries] = {}
    for dep in prediction.data_dependencies or _implicit_series_for(prediction):
        df = read_series(dep, db, natural_key=natural_keys.get(dep))
        quality = "complete" if df.height > 0 else "unavailable"
        series_dict[dep] = EvidenceSeries(
            name=dep,
            frame=df,
            sources=("duckdb_store",),
            fetched_at=datetime.now(timezone.utc),
            quality=quality,  # type: ignore[arg-type]
        )
    return EvidenceBundle(prediction_id=prediction.id, series=series_dict)


def _implicit_series_for(prediction: PredictionConfig) -> list[str]:
    """Walk the prediction's falsification tree and collect series names referenced."""
    out: list[str] = []

    def visit(node: object) -> None:
        params = getattr(node, "parameters", {}) or {}
        for key in ("series", "us_series", "cn_series", "primary_event", "other_event"):
            if key in params and isinstance(params[key], str):
                out.append(params[key])
        # entity_series template
        if "series_template" in params and isinstance(params["series_template"], str):
            template = params["series_template"]
            for soc in params.get("socs_in", []):
                out.append(template.format(soc=soc))
            for soc in params.get("socs_compare", []):
                out.append(template.format(soc=soc))
        # region-derived
        if "region" in params:
            out.append(f"grid.realized_load.{params['region']}")
        for sub in getattr(node, "conditions", []) or []:
            visit(sub)

    visit(prediction.falsification)
    return list(dict.fromkeys(out))  # de-dup, preserve order


def _json_dumps(d: dict[str, object]) -> str:
    import json

    def default(o: object) -> object:
        if hasattr(o, "isoformat"):
            return o.isoformat()
        return str(o)

    return json.dumps(d, default=default)


def _json_loads(s: str) -> dict[str, object]:
    import json

    return json.loads(s)
