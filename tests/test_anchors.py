"""Tests for empirical anchor drift check."""

from __future__ import annotations

from pathlib import Path

import polars as pl

from ccaudit.anchors import load_anchors, render_drift_report, verify_anchors


def test_load_anchors() -> None:
    anchors = load_anchors(Path("config/empirical_anchors.yaml"))
    assert len(anchors) >= 5
    assert any(a["id"] == "dominion_contracted_load" for a in anchors)


def test_verify_anchors_flags_drift() -> None:
    anchors = [
        {"id": "dominion", "label": "Dominion 47 GW", "essay_value": 47.0,
         "live_series": "grid.contracted_load.dominion"},
    ]
    df = pl.DataFrame({"load_gw": [40.0, 42.0]})  # max=42 → -10.6% drift
    results = verify_anchors(anchors, lambda name: df, max_drift=0.05)
    assert results[0].flagged is True
    assert results[0].current_value == 42.0


def test_verify_anchors_no_live_series_does_not_flag() -> None:
    anchors = [{"id": "bain", "label": "Bain", "essay_value": 800.0,
                "live_series": None}]
    results = verify_anchors(anchors, lambda name: None)
    assert results[0].flagged is False


def test_render_drift_report_contains_table() -> None:
    anchors = [{"id": "x", "label": "X anchor", "essay_value": 10.0,
                "live_series": None}]
    results = verify_anchors(anchors, lambda name: None)
    report = render_drift_report(results)
    # Header now uses "Verified from data" / "Manual verification"; both
    # variants should mention the anchor label and counts.
    assert "X anchor" in report
    assert "Manual verification" in report or "Verified" in report


def test_anchor_filter_excludes_unwanted_rows() -> None:
    """fn-6.5: live_filter restricts which rows the verifier considers."""
    import polars as pl
    anchors = [{
        "id": "dominion", "label": "Dominion 47 GW",
        "essay_value": 47.0,
        "live_series": "grid.realized_load.dominion",
        "live_column": "load_gw",
        "live_filter": {"_kind": "contracted"},
    }]
    df = pl.DataFrame({
        "load_gw": [47.0, 982.0, 12.5],
        "_kind": ["contracted", "aggregate_garbage", "realized"],
    })
    results = verify_anchors(anchors, lambda name: df)
    # Filter limits to the row with _kind=contracted → 47.0; no drift.
    assert results[0].current_value == 47.0
    assert results[0].flagged is False


def test_anchor_missing_filter_column_routes_to_manual() -> None:
    """Regression: when live_filter declares a column that is absent from
    the dataframe (the live PDF parser strips _kind), the verifier MUST
    NOT silently bypass the filter and aggregate over the unfiltered frame.
    It must mark the anchor as no-live-data so render_drift_report routes
    it to the 'manual verification required' section instead of producing
    a +1989% false drift alarm.
    """
    anchors = [{
        "id": "dominion", "label": "Dominion 47 GW",
        "essay_value": 47.0,
        "live_series": "grid.realized_load.dominion",
        "live_column": "load_gw",
        "live_filter": {"_kind": "contracted"},
    }]
    # Frame is non-empty but lacks the _kind column. With the previous
    # silent-skip behavior, max(load_gw) = 982 → drift = +1989%, flagged.
    df = pl.DataFrame({"load_gw": [47.0, 982.0, 12.5]})
    results = verify_anchors(anchors, lambda name: df)
    assert results[0].current_value is None, (
        "verifier silently aggregated over the unfiltered frame; this "
        "produced the 982 GW false drift alarm in fn-6.10."
    )
    assert results[0].has_live_data is False
    assert results[0].flagged is False
    assert "_kind" in results[0].notes
    # And render_drift_report must route this to the manual section.
    report = render_drift_report(results)
    assert "## Manual verification required" in report
    manual_section = report.split("## Manual verification required")[1]
    assert "Dominion 47 GW" in manual_section


def test_anchor_filter_matches_zero_rows_routes_to_manual() -> None:
    """When live_filter column IS present but no rows match, the verifier
    must also mark as no-live-data (existing behavior, regression-locked)."""
    anchors = [{
        "id": "dominion", "label": "Dominion 47 GW",
        "essay_value": 47.0,
        "live_series": "grid.realized_load.dominion",
        "live_column": "load_gw",
        "live_filter": {"_kind": "contracted"},
    }]
    df = pl.DataFrame({
        "load_gw": [12.5, 16.6],
        "_kind": ["realized", "internal_forecast_2046"],
    })
    results = verify_anchors(anchors, lambda name: df)
    assert results[0].current_value is None
    assert results[0].has_live_data is False
    assert results[0].flagged is False
