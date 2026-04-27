"""Synthetic-evidence tests for registered predicates.

For each predicate: at least one clearly-satisfied case, one clearly-violated
case, and (where applicable) one ambiguous/unscoreable case.
"""

from __future__ import annotations

from datetime import date, datetime, timezone

import polars as pl
import pytest

from ccaudit.predictions.conditions import (
    PREDICATE_REGISTRY,
    get_predicate,
)
from ccaudit.predictions.models import EvidenceBundle, EvidenceSeries


def _bundle(prediction_id: str, **series: pl.DataFrame) -> EvidenceBundle:
    wrapped = {
        name: EvidenceSeries(
            name=name,
            frame=df,
            sources=("test_source",),
            fetched_at=datetime.now(timezone.utc),
        )
        for name, df in series.items()
    }
    return EvidenceBundle(prediction_id=prediction_id, series=wrapped)


def test_registry_is_populated() -> None:
    assert len(PREDICATE_REGISTRY) >= 15


def test_no_qoq_capex_reduction_no_event_window_open_is_unscoreable() -> None:
    df = pl.DataFrame(
        {
            "entity_id": ["msft", "msft", "googl", "googl"],
            "entity_tags": [["hyperscaler", "big_four"]] * 4,
            "period_end": [date(2026, 6, 30), date(2026, 9, 30), date(2026, 6, 30), date(2026, 9, 30)],
            "qoq_pct_change": [0.05, -0.02, 0.08, 0.01],
            "framing": ["growth"] * 4,
        }
    )
    pred = get_predicate("no_qoq_capex_reduction")
    bundle = EvidenceBundle(
        prediction_id="P1",
        series={
            "corporate_capex.quarterly": EvidenceSeries(
                name="corporate_capex.quarterly",
                frame=df,
                sources=("test",),
                fetched_at=datetime.now(timezone.utc),
            )
        },
        window_start=date(2026, 4, 1),
        window_end=date(2027, 4, 1),
        as_of=date(2026, 10, 1),  # window still open
    )
    out = pred(bundle, {"entity_tags": ["hyperscaler", "big_four"], "threshold_pct": -10, "framing": "efficiency"})
    assert out.truth is None  # window open + no event → unscoreable


def test_no_qoq_capex_reduction_no_event_window_closed_is_falsified() -> None:
    df = pl.DataFrame(
        {
            "entity_id": ["msft"],
            "entity_tags": [["hyperscaler", "big_four"]],
            "period_end": [date(2026, 9, 30)],
            "qoq_pct_change": [0.05],
            "framing": ["growth"],
        }
    )
    bundle = EvidenceBundle(
        prediction_id="P1",
        series={
            "corporate_capex.quarterly": EvidenceSeries(
                name="corporate_capex.quarterly",
                frame=df,
                sources=("test",),
                fetched_at=datetime.now(timezone.utc),
            )
        },
        window_start=date(2026, 4, 1),
        window_end=date(2027, 4, 1),
        as_of=date(2027, 6, 1),  # window closed
    )
    out = get_predicate("no_qoq_capex_reduction")(
        bundle,
        {"entity_tags": ["hyperscaler", "big_four"], "threshold_pct": -10, "framing": "efficiency"},
    )
    assert out.truth is True


def test_no_qoq_capex_reduction_event_present() -> None:
    df = pl.DataFrame(
        {
            "entity_id": ["msft"],
            "entity_tags": [["hyperscaler", "big_four"]],
            "period_end": [date(2026, 9, 30)],
            "qoq_pct_change": [-0.15],
            "framing": ["efficiency"],
        }
    )
    bundle = EvidenceBundle(
        prediction_id="P1",
        series={
            "corporate_capex.quarterly": EvidenceSeries(
                name="corporate_capex.quarterly",
                frame=df,
                sources=("test",),
                fetched_at=datetime.now(timezone.utc),
            )
        },
        window_start=date(2026, 4, 1),
        window_end=date(2027, 4, 1),
        as_of=date(2026, 10, 1),
    )
    out = get_predicate("no_qoq_capex_reduction")(
        bundle,
        {
            "entity_tags": ["hyperscaler", "big_four"],
            "threshold_pct": -10,
            "framing": "efficiency",
        },
    )
    assert out.truth is False


def test_series_below_threshold_streak() -> None:
    df = pl.DataFrame(
        {
            "date": [date(2025, 1, 1), date(2025, 4, 1), date(2025, 7, 1)],
            "value": [0.39, 0.39, 0.41],
        }
    )
    out = get_predicate("series_below_threshold")(
        _bundle("P2", **{"labor.recent_grad_underemployment": df}),
        {"series": "labor.recent_grad_underemployment", "threshold": 0.40, "min_quarters": 2},
    )
    assert out.truth is True


def test_series_below_threshold_no_streak() -> None:
    df = pl.DataFrame(
        {
            "date": [date(2025, 1, 1), date(2025, 4, 1)],
            "value": [0.46, 0.47],
        }
    )
    out = get_predicate("series_below_threshold")(
        _bundle("P2", **{"labor.recent_grad_underemployment": df}),
        {"series": "labor.recent_grad_underemployment", "threshold": 0.40, "min_quarters": 1},
    )
    assert out.truth is False


def test_regional_load_above_breach() -> None:
    df = pl.DataFrame({
        "date": [date(2027, 6, 1)],
        "load_gw": [26.5],
        "_kind": ["realized"],
    })
    out = get_predicate("regional_load_above")(
        _bundle("P5", **{"grid.realized_load.dominion": df}),
        {"region": "dominion", "threshold_gw": 25.0, "kind": "realized"},
    )
    assert out.truth is True


def test_regional_load_above_below() -> None:
    df = pl.DataFrame({
        "date": [date(2027, 6, 1)],
        "load_gw": [12.0],
        "_kind": ["realized"],
    })
    out = get_predicate("regional_load_above")(
        _bundle("P5", **{"grid.realized_load.dominion": df}),
        {"region": "dominion", "threshold_gw": 25.0, "kind": "realized"},
    )
    assert out.truth is False


def test_regional_load_above_ignores_contracted_rows() -> None:
    """Regression: predicate must not silently fire on contracted/queue
    rows when the realized value is below threshold. The Dominion seed
    carries 47 GW contracted alongside 12.5 GW realized; with threshold
    25 GW and default kind=realized, P5 must NOT be falsified."""
    df = pl.DataFrame({
        "region": ["dominion", "dominion"],
        "period_end": [date(2025, 6, 30), date(2025, 12, 31)],
        "load_gw": [47.0, 12.5],
        "_kind": ["contracted", "realized"],
    })
    out = get_predicate("regional_load_above")(
        _bundle("P5", **{"grid.realized_load.dominion": df}),
        {"region": "dominion", "threshold_gw": 25.0, "kind": "realized"},
    )
    assert out.truth is False, (
        "predicate fired on contracted 47 GW row instead of realized 12.5 GW; "
        "this is the cascading false-positive killshot bug."
    )


def test_regional_load_above_realized_breach_with_mixed_kinds() -> None:
    df = pl.DataFrame({
        "region": ["dominion", "dominion"],
        "period_end": [date(2025, 6, 30), date(2027, 12, 31)],
        "load_gw": [47.0, 30.0],
        "_kind": ["contracted", "realized"],
    })
    out = get_predicate("regional_load_above")(
        _bundle("P5", **{"grid.realized_load.dominion": df}),
        {"region": "dominion", "threshold_gw": 25.0, "kind": "realized"},
    )
    assert out.truth is True


def test_regional_load_above_no_kind_column_returns_absence() -> None:
    """Without a _kind column the predicate cannot tell realized from
    contracted/forecast — refuses to score on raw load_gw and returns the
    standard window-aware absence verdict."""
    df = pl.DataFrame({"date": [date(2027, 6, 1)], "load_gw": [982.0]})
    out = get_predicate("regional_load_above")(
        _bundle("P5", **{"grid.realized_load.dominion": df}),
        {"region": "dominion", "threshold_gw": 25.0, "kind": "realized"},
    )
    # No window on the bundle → window_closed=False → truth=None.
    assert out.truth is None, (
        "missing _kind column must produce absence verdict, not a "
        "false positive on raw 982 GW max."
    )


def test_regional_load_above_unknown_kind_returns_absence() -> None:
    df = pl.DataFrame({
        "load_gw": [47.0, 12.5],
        "_kind": ["contracted", "realized"],
    })
    out = get_predicate("regional_load_above")(
        _bundle("P5", **{"grid.realized_load.dominion": df}),
        {"region": "dominion", "threshold_gw": 25.0, "kind": "queue_total"},
    )
    assert out.truth is None  # window-open absence


def test_regional_load_above_ercot_uses_energized_large_load_kind() -> None:
    """ERCOT's realized-equivalent _kind is 'energized_large_load', not
    'realized'. The 233 GW queue_total row must NOT trigger when looking
    for energized_large_load kind."""
    df = pl.DataFrame({
        "region": ["ercot", "ercot"],
        "period_end": [date(2025, 12, 15), date(2025, 9, 30)],
        "load_gw": [233.0, 22.0],
        "_kind": ["queue_total", "energized_large_load"],
    })
    out = get_predicate("regional_load_above")(
        _bundle("P5", **{"grid.realized_load.ercot": df}),
        {"region": "ercot", "threshold_gw": 95.0, "kind": "energized_large_load"},
    )
    assert out.truth is False


def test_pension_underweight_count_satisfied() -> None:
    df = pl.DataFrame(
        {
            "fund_id": ["cppib", "gpif", "abp", "otpp"],
            "framing": ["risk_management"] * 4,
            "fund_tags": [["oecd_major"]] * 4,
            "date": [date(2027, 6, 1)] * 4,
        }
    )
    out = get_predicate("pension_underweight_count")(
        _bundle("P3", **{"pension.underweight_announcement": df}),
        {
            "fund_tags": ["oecd_major"],
            "exclude_funds": ["nbim"],
            "min_announcements": 3,
            "framing": "risk_management",
        },
    )
    assert out.truth is True


def test_pension_underweight_count_unscoreable_window_open() -> None:
    df = pl.DataFrame(
        {
            "fund_id": ["nbim"],
            "framing": ["risk_management"],
            "fund_tags": [["oecd_major"]],
            "date": [date(2027, 6, 1)],
        }
    )
    out = get_predicate("pension_underweight_count")(
        _bundle("P3", **{"pension.underweight_announcement": df}),
        {"exclude_funds": ["nbim"], "min_announcements": 3},
    )
    # Default bundle has no window → window_closed=False → truth=None.
    assert out.truth is None


def test_credentialing_loosened_satisfied() -> None:
    df = pl.DataFrame(
        {
            "body_id": ["ny_bar", "ca_bar", "aicpa", "ama_fsmb"],
            "direction": ["loosen", "loosen", "loosen", "tighten"],
            "date": [date(2027, 1, 1)] * 4,
        }
    )
    out = get_predicate("credentialing_loosened")(
        _bundle("P7", **{"credentialing.rule_changes": df}),
        {"min_bodies": 3},
    )
    assert out.truth is True


def test_credentialing_loosened_unscoreable_window_open() -> None:
    df = pl.DataFrame(
        {
            "body_id": ["ny_bar"],
            "direction": ["tighten"],
            "date": [date(2027, 1, 1)],
        }
    )
    out = get_predicate("credentialing_loosened")(
        _bundle("P7", **{"credentialing.rule_changes": df}),
        {"min_bodies": 3},
    )
    # No window → unscoreable
    assert out.truth is None


def test_unavailable_series_returns_unscoreable() -> None:
    out = get_predicate("series_below_threshold")(
        _bundle("P2"),  # no series at all
        {"series": "labor.recent_grad_underemployment", "threshold": 0.40},
    )
    assert out.truth is None
    assert out.score == 0.5


def test_pe_acquisition_contracted_violated() -> None:
    df = pl.DataFrame(
        {
            "year": [2024, 2025, 2026, 2027],
            "sector": ["healthcare_services"] * 4,
            "deal_count": [120, 130, 132, 128],
        }
    )
    out = get_predicate("pe_acquisition_contracted")(
        _bundle("P10", **{"private_equity.deal_count": df}),
        {
            "sectors": ["healthcare_services"],
            "threshold_pct_change": -0.30,
        },
    )
    assert out.truth is False


def test_pe_acquisition_contracted_satisfied() -> None:
    df = pl.DataFrame(
        {
            "year": [2024, 2025, 2026, 2027],
            "sector": ["healthcare_services"] * 4,
            "deal_count": [200, 200, 100, 90],
        }
    )
    out = get_predicate("pe_acquisition_contracted")(
        _bundle("P10", **{"private_equity.deal_count": df}),
        {
            "sectors": ["healthcare_services"],
            "threshold_pct_change": -0.30,
        },
    )
    assert out.truth is True


def test_unknown_predicate_raises() -> None:
    with pytest.raises(KeyError):
        get_predicate("definitely_not_a_predicate")
