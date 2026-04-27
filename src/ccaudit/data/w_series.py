"""Construct W(t) — cognitive-worker wage bill — for ecology-apparatus
goodness-of-fit (fn-3.4).

W(t) = Σ_socs (employment_q × wage_q) deflated by CPI.

The cognitive-worker SOC selection is itself adversarially testable; the
default cognitive_socs and cpi_base_year live in config/w_series.yaml so a
sensitivity sweep can perturb them.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import polars as pl
import yaml


@dataclass(frozen=True)
class WSeriesConfig:
    cognitive_socs: list[str]
    deflator_series_id: str
    cpi_base_year: int


def load_w_config(path: Path | None = None) -> WSeriesConfig:
    p = path or Path("config/w_series.yaml")
    if not p.exists():
        return WSeriesConfig(
            cognitive_socs=["13", "15"],
            deflator_series_id="CPIAUCSL",
            cpi_base_year=2020,
        )
    raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    return WSeriesConfig(
        cognitive_socs=list(raw.get("cognitive_socs", ["13", "15"])),
        deflator_series_id=str(raw.get("deflator_series_id", "CPIAUCSL")),
        cpi_base_year=int(raw.get("cpi_base_year", 2020)),
    )


def construct_w_series(
    bls_records: Iterable[dict],
    cfg: WSeriesConfig,
) -> pl.DataFrame:
    """Build a quarterly W(t) frame from BLS QCEW/OEWS-shaped records.

    Each record is a flat dict with at least:
      series_id, period_end, value
    The series_id encodes SOC + measure (employment vs avg_wage).
    For the MVP we accept already-aggregated wage-bill rows produced by
    upstream tools.
    """
    if not bls_records:
        return pl.DataFrame({"period_end": [], "wage_bill_real": []})
    df = pl.from_dicts(list(bls_records))
    if "period_end" not in df.columns or "value" not in df.columns:
        return pl.DataFrame({"period_end": [], "wage_bill_real": []})

    # Deflate using the recorded CPI value (assumed already in `value` for
    # the deflator series; default to 1.0 when absent).
    cpi_rows = df.filter(pl.col("series_id") == cfg.deflator_series_id) if "series_id" in df.columns else pl.DataFrame()
    if cpi_rows.height > 0:
        cpi_base = cpi_rows.filter(
            pl.col("period_end").str.starts_with(str(cfg.cpi_base_year))
        )
        base_value = float(cpi_base.head(1)["value"][0]) if cpi_base.height else 100.0
    else:
        base_value = 100.0

    # Sum employment * wage rows tagged with cognitive SOCs.
    if "series_id" not in df.columns:
        # Records lack series_id; return empty frame
        return pl.DataFrame({"period_end": [], "wage_bill_real": []})
    cognitive = df.filter(
        pl.any_horizontal(
            *[pl.col("series_id").str.contains(soc) for soc in cfg.cognitive_socs]
        )
    )
    if cognitive.height == 0:
        return pl.DataFrame({"period_end": [], "wage_bill_real": []})

    agg = cognitive.group_by("period_end").agg(
        pl.col("value").sum().alias("wage_bill_nominal")
    ).sort("period_end")

    # Deflate against CPI (if cpi rows had per-period values, join on period_end)
    if "series_id" in cpi_rows.columns and cpi_rows.height > 0:
        cpi_series = cpi_rows.select(
            pl.col("period_end").alias("period_end"),
            pl.col("value").alias("cpi"),
        )
        agg = agg.join(cpi_series, on="period_end", how="left").with_columns(
            (pl.col("wage_bill_nominal") * (base_value / pl.col("cpi"))).alias("wage_bill_real")
        )
    else:
        agg = agg.with_columns(
            pl.col("wage_bill_nominal").alias("wage_bill_real")
        )
    return agg
