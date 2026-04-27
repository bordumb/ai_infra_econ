"""Seed subsystem (fn-2.3 + fn-2.8): manual-tier sources load from
``data/seeds/<source_id>/<as_of>.csv|.json`` with a sibling
``<as_of>.manifest.yaml`` carrying provenance.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
from collections.abc import Iterable
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from ccaudit.config import SourceConfig
from ccaudit.data import store
from ccaudit.data.parsers import (
    PARSER_REGISTRY,
    ParseContext,
    register_parser,
)
from ccaudit.data.schema import _Record, get_schema


SEED_ROOT = Path("data/seeds")


def _seed_dir(source_id: str) -> Path:
    return SEED_ROOT / source_id


def _read_seed_manifest(manifest_path: Path) -> dict[str, Any]:
    if not manifest_path.exists():
        return {}
    return yaml.safe_load(manifest_path.read_text(encoding="utf-8")) or {}


def _list_seeds(source_id: str) -> list[Path]:
    """All non-manifest seed files for a source, sorted oldest→newest."""
    d = _seed_dir(source_id)
    if not d.exists():
        return []
    seeds = sorted(
        f for f in d.glob("*")
        if f.suffix in {".csv", ".json"} and not f.name.endswith(".manifest.yaml")
    )
    return seeds


def latest_seed(source_id: str) -> Path | None:
    seeds = _list_seeds(source_id)
    return seeds[-1] if seeds else None


def seed_age_days(seed_path: Path) -> int:
    """Days since the seed file's stem (interpreted as YYYY-MM-DD)."""
    try:
        d = datetime.strptime(seed_path.stem, "%Y-%m-%d").date()
    except ValueError:
        return 0
    return (date.today() - d).days


_CADENCE_MAX_DAYS = {
    "daily": 7,
    "weekly": 14,
    "monthly": 35,
    "quarterly": 100,
    "annual": 400,
    "ad_hoc": 730,
}


def is_stale(source: SourceConfig, seed_path: Path) -> bool:
    return seed_age_days(seed_path) > _CADENCE_MAX_DAYS.get(source.cadence, 365)


@register_parser("generic_csv_seed")
def parse_generic_csv_seed(
    raw: bytes,
    spec: dict[str, Any],
    ctx: ParseContext,
) -> list[_Record]:
    if not raw:
        return []
    schema_name = spec.get("schema", "GenericRecord")
    schema_cls = get_schema(schema_name)
    prov = ctx.provenance(raw)
    text = raw.decode("utf-8")
    rows: list[dict[str, Any]]
    if text.lstrip().startswith(("[", "{")):
        loaded = json.loads(text)
        rows = loaded if isinstance(loaded, list) else [loaded]
    else:
        rows = list(csv.DictReader(io.StringIO(text)))
    out: list[_Record] = []
    for row in rows:
        # Coerce JSON-list-shaped tag fields written as comma strings.
        normalized = {k: _coerce(v) for k, v in row.items()}
        try:
            obj = schema_cls(**{**normalized, **prov})
        except Exception:
            # GenericRecord fallback when the row doesn't fit the named schema.
            obj = get_schema("GenericRecord")(payload=normalized, **prov)
        out.append(obj)
    return out


def _coerce(v: Any) -> Any:
    if isinstance(v, str):
        if v.startswith("[") and v.endswith("]"):
            try:
                return json.loads(v)
            except ValueError:
                inner = v[1:-1].strip()
                if not inner:
                    return []
                return [item.strip() for item in inner.split(",")]
        if v.replace(".", "", 1).replace("-", "", 1).isdigit():
            try:
                return float(v) if "." in v else int(v)
            except ValueError:
                return v
    return v


async def ingest_seeded_source(source: SourceConfig, *, db: object) -> Any:
    """Load latest seed for a manual-tier source into the store."""
    from ccaudit.data.ingest import IngestionResult

    seed = latest_seed(source.id)
    if seed is None:
        return IngestionResult(
            source_id=source.id,
            status="skipped_manual",
            rows=0,
            series_written=[],
            skip_reason="no seed file present",
        )
    if is_stale(source, seed):
        age = seed_age_days(seed)
        return IngestionResult(
            source_id=source.id,
            status="skipped_manual",
            rows=0,
            series_written=[],
            skip_reason=f"stale ({age} days; cadence={source.cadence})",
        )
    raw = seed.read_bytes()
    parser = PARSER_REGISTRY[source.parser]
    ctx = ParseContext(
        source_id=source.id,
        fetch_url=str(seed),
        parser_name=source.parser,
    )
    spec = dict(source.parser_spec)
    records = parser(raw, spec, ctx)
    if not records:
        # Empty seed file IS the data point ("looked, found nothing").
        # Distinguish from "raw bytes are non-empty but parser returned []"
        # — the former is a deliberate operator statement.
        try:
            text = raw.decode("utf-8").strip()
            is_empty_array = text in ("[]", "{}", "")
        except UnicodeDecodeError:
            is_empty_array = False
        if is_empty_array:
            return IngestionResult(
                source_id=source.id,
                status="complete",
                rows=0,
                series_written=list(source.series),
                targets_attempted=1,
                targets_succeeded=1,
            )
        return IngestionResult(
            source_id=source.id,
            status="unavailable",
            rows=0,
            series_written=[],
            skip_reason="seed parsed to zero records (non-empty bytes)",
        )
    written: list[str] = []
    rows_total = 0
    payload = [r.model_dump(mode="json") for r in records]
    for series_name in source.series:
        result = store.write_records(
            series_name=series_name,
            source_id=source.id,
            records=payload,
            db=db,  # type: ignore[arg-type]
        )
        written.append(series_name)
        rows_total += result.rows_written
    return IngestionResult(
        source_id=source.id,
        status="complete",
        rows=rows_total,
        series_written=written,
        targets_attempted=1,
        targets_succeeded=1,
    )


def list_all_seeds() -> list[dict[str, Any]]:
    """Inventory of every seed under data/seeds/ — used by `ccaudit seed list/status`."""
    if not SEED_ROOT.exists():
        return []
    out: list[dict[str, Any]] = []
    for source_dir in sorted(SEED_ROOT.iterdir()):
        if not source_dir.is_dir():
            continue
        for seed in _list_seeds(source_dir.name):
            manifest = _read_seed_manifest(seed.with_suffix(".manifest.yaml"))
            out.append(
                {
                    "source_id": source_dir.name,
                    "seed_file": str(seed),
                    "as_of": seed.stem,
                    "age_days": seed_age_days(seed),
                    "sha256": hashlib.sha256(seed.read_bytes()).hexdigest()[:16],
                    "manifest": manifest,
                }
            )
    return out
