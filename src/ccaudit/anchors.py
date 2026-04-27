"""Empirical-anchor drift check (fn-3.1, hardened in fn-6.5/6.10)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class AnchorCheckResult:
    id: str
    label: str
    essay_value: float
    current_value: float | None
    delta_pct: float | None
    flagged: bool
    notes: str
    has_live_data: bool = False


def load_anchors(path: Path | None = None) -> list[dict[str, Any]]:
    p = path or Path("config/empirical_anchors.yaml")
    raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    return list(raw.get("anchors", []))


def verify_anchors(
    anchors: list[dict[str, Any]],
    series_lookup,
    *,
    max_drift: float = 0.05,
) -> list[AnchorCheckResult]:
    """Per-anchor verification with optional column filter and aggregation.

    Anchor entry can declare:
      live_series: str
      live_column: str       (default: load_gw|value|capex_total_usd|capex)
      live_filter: dict      (e.g., {_kind: contracted}) — exact-match
      live_aggregation: str  (max|min|mean|last; default: max)
    """
    out: list[AnchorCheckResult] = []
    for a in anchors:
        live = a.get("live_series")
        essay_value = float(a.get("essay_value"))
        current_value: float | None = None
        notes = ""
        has_live_data = False
        if live is None:
            notes = "no live series; manual verification required"
        else:
            df = series_lookup(live) if callable(series_lookup) else None
            if df is None or getattr(df, "is_empty", lambda: True)():
                notes = f"series {live!r} unavailable in store"
            else:
                # Optional row filter
                live_filter = a.get("live_filter") or {}
                missing_filter_cols: list[str] = []
                if live_filter:
                    import polars as pl
                    for col, val in live_filter.items():
                        if col in df.columns:
                            df = df.filter(pl.col(col) == val)
                        else:
                            missing_filter_cols.append(col)
                if missing_filter_cols:
                    # Filter column absent: refuse to compute on the
                    # unfiltered frame. Route to manual verification.
                    notes = (
                        f"series {live!r} present but column "
                        f"{missing_filter_cols[0]!r} (declared in "
                        "live_filter) missing — cannot isolate the "
                        "essay-relevant rows; manual verification required"
                    )
                elif df.is_empty():
                    notes = f"series {live!r} has no rows matching filter {live_filter!r}"
                else:
                    has_live_data = True
                    # Pick the value column
                    explicit_col = a.get("live_column")
                    candidates = (
                        [explicit_col] if explicit_col
                        else ["load_gw", "value", "capex_total_usd", "capex"]
                    )
                    col = next((c for c in candidates if c and c in df.columns), None)
                    if col is None:
                        notes = f"series {live!r} present but no numeric value column"
                        has_live_data = False
                    else:
                        agg = a.get("live_aggregation", "max")
                        col_data = df.get_column(col)
                        if agg == "max":
                            current_value = float(col_data.max())
                        elif agg == "min":
                            current_value = float(col_data.min())
                        elif agg == "mean":
                            current_value = float(col_data.mean())
                        elif agg == "last":
                            current_value = float(col_data.tail(1)[0])
                        else:
                            current_value = float(col_data.max())

        delta_pct: float | None = None
        flagged = False
        if current_value is not None and essay_value:
            delta_pct = (current_value - essay_value) / essay_value
            flagged = abs(delta_pct) > max_drift
        out.append(AnchorCheckResult(
            id=a["id"], label=a["label"], essay_value=essay_value,
            current_value=current_value, delta_pct=delta_pct,
            flagged=flagged, notes=notes,
            has_live_data=has_live_data,
        ))
    return out


def render_drift_report(results: list[AnchorCheckResult]) -> str:
    """fn-6.10: split into verified-from-data vs manual-verification sections."""
    verified = [r for r in results if r.has_live_data]
    manual = [r for r in results if not r.has_live_data]
    flagged_count = sum(1 for r in verified if r.flagged)
    lines = ["# Empirical-anchor drift check\n"]
    lines.append(f"Verified from data: {len(verified)} ({flagged_count} flagged)")
    lines.append(f"Manual verification required: {len(manual)}\n")

    if verified:
        lines.append("\n## Verified from data\n")
        lines.append("| Anchor | Essay | Current | Δ% | Flagged |")
        lines.append("|---|---:|---:|---:|---|")
        for r in verified:
            cur = "—" if r.current_value is None else f"{r.current_value:.2f}"
            delta = "—" if r.delta_pct is None else f"{r.delta_pct:+.1%}"
            flag = "**YES**" if r.flagged else " "
            lines.append(f"| {r.label} | {r.essay_value:.2f} | {cur} | {delta} | {flag} |")

    if manual:
        lines.append("\n## Manual verification required\n")
        lines.append("| Anchor | Essay value | Reason |")
        lines.append("|---|---:|---|")
        for r in manual:
            lines.append(f"| {r.label} | {r.essay_value:.2f} | {r.notes or '—'} |")

    return "\n".join(lines) + "\n"
