"""Tests for W(t) construction."""

from __future__ import annotations

from ccaudit.data.w_series import WSeriesConfig, construct_w_series, load_w_config


def test_load_w_config_defaults() -> None:
    cfg = load_w_config()
    assert "13" in cfg.cognitive_socs
    assert "15" in cfg.cognitive_socs


def test_construct_w_series_aggregates_cognitive_socs() -> None:
    cfg = WSeriesConfig(cognitive_socs=["13", "15"], deflator_series_id="CPIAUCSL", cpi_base_year=2020)
    records = [
        {"series_id": "OEWS_13_avg_wage", "period_end": "2024-12-31", "value": 50_000},
        {"series_id": "QCEW_15_employment", "period_end": "2024-12-31", "value": 5_000_000},
        {"series_id": "OEWS_99_unrelated", "period_end": "2024-12-31", "value": 1_000_000},
    ]
    df = construct_w_series(records, cfg)
    assert df.height == 1
    assert df["wage_bill_real"][0] == 50_000 + 5_000_000


def test_construct_w_series_empty_when_no_cognitive() -> None:
    cfg = WSeriesConfig(cognitive_socs=["13"], deflator_series_id="X", cpi_base_year=2020)
    records = [{"series_id": "OEWS_99", "period_end": "2024-12-31", "value": 1.0}]
    df = construct_w_series(records, cfg)
    assert df.height == 0
