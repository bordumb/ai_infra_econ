"""Predicate registry. Each predicate is a pure function (Evidence, params) -> Result.

The registry is the *only* place predicate names map to behavior. Falsification
conditions in ``config/predictions.yaml`` reference predicates by name. Adding a
new predicate = writing one decorated function. No other code changes.

Composite predicates ``composite_or`` / ``composite_and`` are themselves
registered and evaluate their sub-conditions recursively via the scorer. They
are dispatched specially in ``scoring.score_prediction``.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date

import polars as pl

from ccaudit.predictions.models import (
    EvidenceBundle,
    PredicateParameters,
    PredicateResult,
)

Predicate = Callable[[EvidenceBundle, PredicateParameters], PredicateResult]

PREDICATE_REGISTRY: dict[str, Predicate] = {}


def register_predicate(name: str) -> Callable[[Predicate], Predicate]:
    """Decorator that registers a predicate under ``name``."""

    def decorator(fn: Predicate) -> Predicate:
        if name in PREDICATE_REGISTRY:
            raise ValueError(f"predicate {name!r} already registered")
        PREDICATE_REGISTRY[name] = fn
        return fn

    return decorator


def get_predicate(name: str) -> Predicate:
    if name not in PREDICATE_REGISTRY:
        raise KeyError(
            f"unknown predicate {name!r}; registered: {sorted(PREDICATE_REGISTRY)}"
        )
    return PREDICATE_REGISTRY[name]


def _series_or_unavailable(
    name: str, evidence: EvidenceBundle, predicate_name: str
) -> PredicateResult | pl.DataFrame:
    if not evidence.has(name):
        return PredicateResult(
            name=predicate_name,
            truth=None,
            score=0.5,
            evidence=(),
            notes=(f"series {name!r} unavailable",),
        )
    return evidence.get(name).frame


def _absence_verdict(
    predicate_name: str,
    evidence: EvidenceBundle,
    *,
    notes: tuple[str, ...] = (),
) -> PredicateResult:
    """Standard verdict when no qualifying record was found.

    Returns truth=None (unscoreable) while the prediction window is still
    open; truth=True (falsified — predicted event never occurred) only after
    the window closes.
    """
    if evidence.window_closed:
        return PredicateResult(
            name=predicate_name,
            truth=True,
            score=1.0,
            notes=notes + ("window closed; no qualifying event",),
        )
    return PredicateResult(
        name=predicate_name,
        truth=None,
        score=0.5,
        notes=notes + ("window open; awaiting events",),
    )


# ---------------------------------------------------------------------------
# Capex / equity predicates (P1)
# ---------------------------------------------------------------------------


@register_predicate("no_qoq_capex_reduction")
def no_qoq_capex_reduction(
    evidence: EvidenceBundle, params: PredicateParameters
) -> PredicateResult:
    """True if NO entity in the tagged set posted a QoQ capex reduction
    beyond ``threshold_pct`` framed as ``framing`` *within the prediction
    window*. Returns truth=None (unscoreable) while the window is still open
    and no event has been observed — absence-of-event only counts as
    falsification once we've waited long enough to know.
    """
    df_or_result = _series_or_unavailable(
        "corporate_capex.quarterly", evidence, "no_qoq_capex_reduction"
    )
    if isinstance(df_or_result, PredicateResult):
        return df_or_result
    df = df_or_result
    threshold_pct = float(params.get("threshold_pct", -10.0)) / 100.0
    framing = params.get("framing")
    entity_tags = set(params.get("entity_tags", []))

    candidates = df
    if entity_tags and "entity_tags" in df.columns:
        candidates = candidates.filter(
            pl.col("entity_tags").list.set_intersection(list(entity_tags)).list.len() > 0
        )
    if "qoq_pct_change" not in candidates.columns:
        candidates = candidates.sort(["entity_id", "period_end"]).with_columns(
            (pl.col("capex").pct_change().over("entity_id")).alias("qoq_pct_change")
        )
    candidates = candidates.filter(pl.col("qoq_pct_change").is_not_null())

    # Restrict to events within the prediction window.
    if evidence.window_start is not None and "period_end" in candidates.columns:
        candidates = candidates.filter(pl.col("period_end") >= evidence.window_start)
    if evidence.window_end is not None and "period_end" in candidates.columns:
        candidates = candidates.filter(pl.col("period_end") <= evidence.window_end)

    matched = candidates.filter(pl.col("qoq_pct_change") <= threshold_pct)
    if framing and "framing" in matched.columns:
        matched = matched.filter(pl.col("framing") == framing)

    if matched.height > 0:
        return PredicateResult(
            name="no_qoq_capex_reduction",
            truth=False,
            score=0.0,
            evidence=tuple(matched.get_column("entity_id").unique().to_list()),
            notes=(f"matched_rows={matched.height}",),
        )
    # No matching event yet. Falsification only after window closes.
    if evidence.window_closed:
        return PredicateResult(
            name="no_qoq_capex_reduction",
            truth=True,
            score=1.0,
            notes=("window closed with zero matching events",),
        )
    return PredicateResult(
        name="no_qoq_capex_reduction",
        truth=None,
        score=0.5,
        notes=("window still open; awaiting events",),
    )


@register_predicate("positive_market_reaction_following_reduction")
def positive_market_reaction_following_reduction(
    evidence: EvidenceBundle, params: PredicateParameters
) -> PredicateResult:
    """True if the equity reaction following observed reductions was positive
    above ``threshold_pct`` within ``window_days``."""
    capex_or = _series_or_unavailable(
        "corporate_capex.quarterly", evidence, "positive_market_reaction"
    )
    if isinstance(capex_or, PredicateResult):
        return capex_or
    pe_or = _series_or_unavailable(
        "equity_multiples.forward_pe", evidence, "positive_market_reaction"
    )
    if isinstance(pe_or, PredicateResult):
        return pe_or

    threshold_pct = float(params.get("threshold_pct", 5.0)) / 100.0
    window_days = int(params.get("window_days", 10))

    capex = capex_or.filter(pl.col("qoq_pct_change") <= -0.10) if "qoq_pct_change" in capex_or.columns else capex_or
    if capex.height == 0:
        return PredicateResult(
            name="positive_market_reaction_following_reduction",
            truth=False,
            score=0.0,
            evidence=(),
            notes=("no capex reductions to evaluate",),
        )
    matches: list[str] = []
    for row in capex.iter_rows(named=True):
        entity_id = row["entity_id"]
        announced = row["announced_at"]
        window = pe_or.filter(
            (pl.col("entity_id") == entity_id)
            & (pl.col("date") >= announced)
            & (pl.col("date") <= announced + pl.duration(days=window_days))
        )
        if window.height < 2:
            continue
        first = float(window.head(1).get_column("forward_pe")[0])
        last = float(window.tail(1).get_column("forward_pe")[0])
        if first > 0 and (last - first) / first >= threshold_pct:
            matches.append(entity_id)

    truth = len(matches) > 0
    return PredicateResult(
        name="positive_market_reaction_following_reduction",
        truth=truth,
        score=1.0 if truth else 0.0,
        evidence=tuple(matches),
        notes=(f"reductions_evaluated={capex.height}", f"positive_reactions={len(matches)}"),
    )


# ---------------------------------------------------------------------------
# Generic numeric predicates
# ---------------------------------------------------------------------------


@register_predicate("series_below_threshold")
def series_below_threshold(
    evidence: EvidenceBundle, params: PredicateParameters
) -> PredicateResult:
    """Truth=True if ``series`` value remains below ``threshold`` for at least
    ``min_quarters`` consecutive quarters."""
    name = params["series"]
    df_or = _series_or_unavailable(name, evidence, "series_below_threshold")
    if isinstance(df_or, PredicateResult):
        return df_or
    threshold = float(params["threshold"])
    min_q = int(params.get("min_quarters", 1))
    df = df_or.sort("date")
    below = df.with_columns((pl.col("value") < threshold).alias("below_thresh"))
    streak = 0
    max_streak = 0
    for v in below.get_column("below_thresh").to_list():
        if v:
            streak += 1
            max_streak = max(max_streak, streak)
        else:
            streak = 0
    truth = max_streak >= min_q
    return PredicateResult(
        name="series_below_threshold",
        truth=truth,
        score=1.0 if truth else 0.0,
        evidence=(name,),
        notes=(f"max_streak={max_streak}", f"required={min_q}"),
    )


@register_predicate("regional_load_above")
def regional_load_above(
    evidence: EvidenceBundle, params: PredicateParameters
) -> PredicateResult:
    """Truth=True if realized grid load in ``region`` exceeds ``threshold_gw``.

    Filters rows by ``_kind == kind`` (default ``"realized"``) before the
    threshold check. Without this filter, contracted/queue/forecast rows in
    the same series silently trip the predicate. When the ``_kind`` column
    is missing, or no rows match the requested kind, returns the standard
    window-aware absence verdict — never a false positive on raw load_gw.
    """
    region = params["region"]
    kind = str(params.get("kind", "realized"))
    series_name = f"grid.realized_load.{region}"
    df_or = _series_or_unavailable(series_name, evidence, "regional_load_above")
    if isinstance(df_or, PredicateResult):
        return df_or
    threshold = float(params["threshold_gw"])
    df = df_or
    if df.is_empty() or "load_gw" not in df.columns:
        return _absence_verdict(
            "regional_load_above", evidence,
            notes=(f"series {series_name!r} present but no load_gw rows",),
        )
    if "_kind" not in df.columns:
        return _absence_verdict(
            "regional_load_above", evidence,
            notes=(
                f"series {series_name!r} missing required '_kind' column "
                f"(needed to isolate kind={kind!r}); refusing to score on "
                "unfiltered load_gw",
            ),
        )
    matching = df.filter(pl.col("_kind") == kind)
    if matching.is_empty():
        return _absence_verdict(
            "regional_load_above", evidence,
            notes=(f"series {series_name!r} has no rows with _kind={kind!r}",),
        )
    truth = bool((matching.get_column("load_gw") >= threshold).any())
    return PredicateResult(
        name="regional_load_above",
        truth=truth,
        score=1.0 if truth else 0.0,
        evidence=(series_name,),
        notes=(f"kind={kind!r}", f"matching_rows={matching.height}"),
    )


# ---------------------------------------------------------------------------
# Cohort / labor predicates (P2)
# ---------------------------------------------------------------------------


@register_predicate("cohort_pattern_inverted")
def cohort_pattern_inverted(
    evidence: EvidenceBundle, params: PredicateParameters
) -> PredicateResult:
    """Truth=True if the entry-cohort series is *higher* than baseline while
    senior is *lower* (the inverted-from-prediction pattern). Falsifies P2."""
    entry = params["entry_series"]
    senior = params["senior_series"]
    e_or = _series_or_unavailable(entry, evidence, "cohort_pattern_inverted")
    s_or = _series_or_unavailable(senior, evidence, "cohort_pattern_inverted")
    if isinstance(e_or, PredicateResult):
        return e_or
    if isinstance(s_or, PredicateResult):
        return s_or
    e_baseline = float(e_or.get_column("baseline").mean() or 0.0)
    s_baseline = float(s_or.get_column("baseline").mean() or 0.0)
    e_now = float(e_or.tail(1).get_column("value")[0])
    s_now = float(s_or.tail(1).get_column("value")[0])
    truth = e_now > e_baseline and s_now < s_baseline
    return PredicateResult(
        name="cohort_pattern_inverted",
        truth=truth,
        score=1.0 if truth else 0.0,
        evidence=(entry, senior),
        notes=(f"e_now={e_now:.3f}", f"s_now={s_now:.3f}"),
    )


@register_predicate("pattern_uniform_across_occupations")
def pattern_uniform_across_occupations(
    evidence: EvidenceBundle, params: PredicateParameters
) -> PredicateResult:
    """Truth=True if the entry-cohort decline observed in target SOCs is
    statistically indistinguishable from comparison SOCs."""
    template = params["series_template"]
    socs_in = list(params["socs_in"])
    socs_compare = list(params["socs_compare"])

    def avg_change(soc: int) -> float | None:
        name = template.format(soc=soc)
        if not evidence.has(name):
            return None
        df = evidence.get(name).frame.sort("date")
        if df.height < 2:
            return None
        first = float(df.head(1).get_column("value")[0])
        last = float(df.tail(1).get_column("value")[0])
        if first == 0:
            return None
        return (last - first) / first

    in_changes = [c for soc in socs_in if (c := avg_change(soc)) is not None]
    cmp_changes = [c for soc in socs_compare if (c := avg_change(soc)) is not None]
    if not in_changes or not cmp_changes:
        return PredicateResult(
            name="pattern_uniform_across_occupations",
            truth=None,
            score=0.5,
            notes=("insufficient series",),
        )
    avg_in = sum(in_changes) / len(in_changes)
    avg_cmp = sum(cmp_changes) / len(cmp_changes)
    truth = abs(avg_in - avg_cmp) < 0.05
    return PredicateResult(
        name="pattern_uniform_across_occupations",
        truth=truth,
        score=1.0 if truth else 0.0,
        evidence=tuple(template.format(soc=s) for s in socs_in + socs_compare),
        notes=(f"avg_in={avg_in:.3f}", f"avg_cmp={avg_cmp:.3f}"),
    )


# ---------------------------------------------------------------------------
# Pension predicates (P3)
# ---------------------------------------------------------------------------


@register_predicate("pension_underweight_count")
def pension_underweight_count(
    evidence: EvidenceBundle, params: PredicateParameters
) -> PredicateResult:
    """Truth=True if ≥``min_announcements`` qualifying funds publicly underweight
    mega-cap tech with the requested ``framing``."""
    df_or = _series_or_unavailable(
        "pension.underweight_announcement", evidence, "pension_underweight_count"
    )
    if isinstance(df_or, PredicateResult):
        return df_or
    df = df_or
    min_n = int(params.get("min_announcements", 3))
    excludes = set(params.get("exclude_funds", []))
    framing = params.get("framing")
    fund_tags = set(params.get("fund_tags", []))

    qualifying = df.filter(~pl.col("fund_id").is_in(list(excludes)))
    if framing and "framing" in qualifying.columns:
        qualifying = qualifying.filter(pl.col("framing") == framing)
    if fund_tags and "fund_tags" in qualifying.columns:
        qualifying = qualifying.filter(
            pl.col("fund_tags").list.set_intersection(list(fund_tags)).list.len() > 0
        )
    n = qualifying.get_column("fund_id").n_unique()
    if n >= min_n:
        return PredicateResult(
            name="pension_underweight_count",
            truth=True,
            score=1.0,
            evidence=tuple(qualifying.get_column("fund_id").unique().to_list()),
            notes=(f"qualifying_funds={n}", f"required={min_n}"),
        )
    # Below threshold: window-aware (only count as "predicted event didn't occur" after window closes)
    return _absence_verdict(
        "pension_underweight_count",
        evidence,
        notes=(f"qualifying_funds={n}", f"required={min_n}"),
    )


@register_predicate("announcement_coincidence_required")
def announcement_coincidence_required(
    evidence: EvidenceBundle, params: PredicateParameters
) -> PredicateResult:
    """Truth=True if at least one ``primary_event`` falls within
    ``window_days`` of an ``other_event``."""
    p_or = _series_or_unavailable(params["primary_event"], evidence, "coincidence")
    o_or = _series_or_unavailable(params["other_event"], evidence, "coincidence")
    if isinstance(p_or, PredicateResult):
        return p_or
    if isinstance(o_or, PredicateResult):
        return o_or
    window = int(params.get("window_days", 90))
    primary_dates = p_or.get_column("date").to_list()
    other_dates = o_or.get_column("date").to_list()
    coincident = any(
        abs((p - o).days) <= window for p in primary_dates for o in other_dates
    )
    return PredicateResult(
        name="announcement_coincidence_required",
        truth=coincident,
        score=1.0 if coincident else 0.0,
    )


# ---------------------------------------------------------------------------
# Geopolitics (P4)
# ---------------------------------------------------------------------------


@register_predicate("rupture_order_inverted")
def rupture_order_inverted(
    evidence: EvidenceBundle, params: PredicateParameters
) -> PredicateResult:
    us_or = _series_or_unavailable(params["us_series"], evidence, "rupture_order")
    cn_or = _series_or_unavailable(params["cn_series"], evidence, "rupture_order")
    if isinstance(us_or, PredicateResult):
        return us_or
    if isinstance(cn_or, PredicateResult):
        return cn_or
    margin_max = int(params.get("margin_months_max", 3))

    us_drop = _first_drawdown(us_or)
    cn_drop = _first_drawdown(cn_or)
    if us_drop is None or cn_drop is None:
        return PredicateResult(name="rupture_order_inverted", truth=None, score=0.5)
    delta_months = (us_drop - cn_drop).days / 30.4
    truth = delta_months > margin_max  # CN ruptured first by more than allowed margin
    return PredicateResult(
        name="rupture_order_inverted",
        truth=truth,
        score=1.0 if truth else 0.0,
        notes=(f"delta_months={delta_months:.1f}",),
    )


@register_predicate("synchronous_rupture")
def synchronous_rupture(
    evidence: EvidenceBundle, params: PredicateParameters
) -> PredicateResult:
    us_or = _series_or_unavailable(params["us_series"], evidence, "synchronous_rupture")
    cn_or = _series_or_unavailable(params["cn_series"], evidence, "synchronous_rupture")
    if isinstance(us_or, PredicateResult):
        return us_or
    if isinstance(cn_or, PredicateResult):
        return cn_or
    window = int(params.get("window_months", 3))
    us_drop = _first_drawdown(us_or)
    cn_drop = _first_drawdown(cn_or)
    if us_drop is None or cn_drop is None:
        return PredicateResult(name="synchronous_rupture", truth=None, score=0.5)
    delta_months = abs((us_drop - cn_drop).days) / 30.4
    truth = delta_months <= window
    return PredicateResult(
        name="synchronous_rupture",
        truth=truth,
        score=1.0 if truth else 0.0,
        notes=(f"delta_months={delta_months:.1f}",),
    )


def _first_drawdown(df: pl.DataFrame, threshold: float = -0.20) -> date | None:
    if "value" not in df.columns or "date" not in df.columns:
        return None
    sorted_df = df.sort("date")
    values = sorted_df.get_column("value").to_list()
    dates = sorted_df.get_column("date").to_list()
    if not values:
        return None
    peak = values[0]
    for v, d in zip(values, dates, strict=True):
        if v > peak:
            peak = v
        if peak > 0 and (v - peak) / peak <= threshold:
            return d
    return None


# ---------------------------------------------------------------------------
# Reskilling (P6)
# ---------------------------------------------------------------------------


@register_predicate("reskilling_outcomes_above")
def reskilling_outcomes_above(
    evidence: EvidenceBundle, params: PredicateParameters
) -> PredicateResult:
    """Truth=True if any named program reports outcomes above ``threshold_pct``."""
    df_or = _series_or_unavailable(
        "reskilling.outcomes", evidence, "reskilling_outcomes_above"
    )
    if isinstance(df_or, PredicateResult):
        return df_or
    threshold = float(params["threshold_pct"])
    programs = list(params["programs"])
    df = df_or.filter(pl.col("program").is_in(programs))
    if df.height == 0:
        return PredicateResult(
            name="reskilling_outcomes_above", truth=None, score=0.5
        )
    truth = bool((df.get_column("transition_rate") >= threshold).any())
    return PredicateResult(
        name="reskilling_outcomes_above",
        truth=truth,
        score=1.0 if truth else 0.0,
    )


@register_predicate("no_published_evaluation")
def no_published_evaluation(
    evidence: EvidenceBundle, params: PredicateParameters
) -> PredicateResult:
    df_or = _series_or_unavailable(
        "reskilling.outcomes", evidence, "no_published_evaluation"
    )
    if isinstance(df_or, PredicateResult):
        return _absence_verdict(
            "no_published_evaluation", evidence,
            notes=("no series at all",),
        )
    programs = list(params["programs"])
    df = df_or.filter(pl.col("program").is_in(programs))
    if df.height > 0:
        return PredicateResult(
            name="no_published_evaluation", truth=False, score=0.0,
        )
    return _absence_verdict("no_published_evaluation", evidence)


# ---------------------------------------------------------------------------
# Credentialing (P7)
# ---------------------------------------------------------------------------


@register_predicate("credentialing_loosened")
def credentialing_loosened(
    evidence: EvidenceBundle, params: PredicateParameters
) -> PredicateResult:
    df_or = _series_or_unavailable(
        "credentialing.rule_changes", evidence, "credentialing_loosened"
    )
    if isinstance(df_or, PredicateResult):
        return df_or
    min_n = int(params.get("min_bodies", 3))
    loosened = df_or.filter(pl.col("direction") == "loosen")
    n = loosened.get_column("body_id").n_unique()
    if n >= min_n:
        return PredicateResult(
            name="credentialing_loosened", truth=True, score=1.0,
            notes=(f"loosening_bodies={n}",),
        )
    return _absence_verdict(
        "credentialing_loosened", evidence,
        notes=(f"loosening_bodies={n}", f"required={min_n}"),
    )


@register_predicate("license_issuance_growth_above")
def license_issuance_growth_above(
    evidence: EvidenceBundle, params: PredicateParameters
) -> PredicateResult:
    df_or = _series_or_unavailable(
        "credentialing.license_issuance", evidence, "license_issuance"
    )
    if isinstance(df_or, PredicateResult):
        return df_or
    threshold = float(params["threshold_annualized_pct"])
    df = df_or.sort("date")
    if df.height < 2:
        return PredicateResult(
            name="license_issuance_growth_above", truth=None, score=0.5
        )
    first = float(df.head(1).get_column("issuances")[0])
    last = float(df.tail(1).get_column("issuances")[0])
    span_years = (
        df.tail(1).get_column("date")[0] - df.head(1).get_column("date")[0]
    ).days / 365.25
    if first <= 0 or span_years <= 0:
        return PredicateResult(
            name="license_issuance_growth_above", truth=None, score=0.5
        )
    cagr = (last / first) ** (1.0 / span_years) - 1.0
    truth = cagr >= threshold
    return PredicateResult(
        name="license_issuance_growth_above",
        truth=truth,
        score=1.0 if truth else 0.0,
        notes=(f"cagr={cagr:.3%}",),
    )


# ---------------------------------------------------------------------------
# Periphery (P8)
# ---------------------------------------------------------------------------


@register_predicate("all_periphery_stable")
def all_periphery_stable(
    evidence: EvidenceBundle, params: PredicateParameters
) -> PredicateResult:
    df_or = _series_or_unavailable(
        params["series"], evidence, "all_periphery_stable"
    )
    if isinstance(df_or, PredicateResult):
        return df_or
    jurisdictions = list(params["jurisdictions"])
    df = df_or.filter(pl.col("jurisdiction").is_in(jurisdictions))
    if df.height == 0:
        return PredicateResult(name="all_periphery_stable", truth=None, score=0.5)
    summary = df.group_by("jurisdiction").agg(
        pl.col("value").last().alias("last"),
        pl.col("value").first().alias("first"),
    )
    summary = summary.with_columns(
        ((pl.col("last") - pl.col("first")) / pl.col("first")).alias("delta")
    )
    truth = bool((summary.get_column("delta") >= 0.0).all())
    return PredicateResult(
        name="all_periphery_stable",
        truth=truth,
        score=1.0 if truth else 0.0,
    )


@register_predicate("reversal_unrelated_to_ai")
def reversal_unrelated_to_ai(
    evidence: EvidenceBundle, params: PredicateParameters
) -> PredicateResult:
    df_or = _series_or_unavailable(
        "capital_flows.fdi.attribution", evidence, "reversal_unrelated_to_ai"
    )
    if isinstance(df_or, PredicateResult):
        return df_or
    threshold = float(params.get("attribution_threshold", 0.5))
    df = df_or.filter(pl.col("jurisdiction").is_in(list(params["jurisdictions"])))
    if df.height == 0:
        return PredicateResult(name="reversal_unrelated_to_ai", truth=None, score=0.5)
    avg_attribution = float(df.get_column("ai_attribution_share").mean() or 0.0)
    truth = avg_attribution < threshold
    return PredicateResult(
        name="reversal_unrelated_to_ai",
        truth=truth,
        score=1.0 if truth else 0.0,
        notes=(f"avg_ai_attribution={avg_attribution:.2f}",),
    )


# ---------------------------------------------------------------------------
# Political form (P9)
# ---------------------------------------------------------------------------


@register_predicate("primary_targets_capital_regulation")
def primary_targets_capital_regulation(
    evidence: EvidenceBundle, params: PredicateParameters
) -> PredicateResult:
    df_or = _series_or_unavailable(
        "political.targeting", evidence, "primary_targets_capital_regulation"
    )
    if isinstance(df_or, PredicateResult):
        return df_or
    min_share = float(params.get("min_share", 0.5))
    capital = df_or.filter(pl.col("target") == "capital_regulation")
    total = df_or.height
    if total == 0:
        return PredicateResult(
            name="primary_targets_capital_regulation", truth=None, score=0.5
        )
    share = capital.height / total
    truth = share >= min_share
    return PredicateResult(
        name="primary_targets_capital_regulation",
        truth=truth,
        score=1.0 if truth else 0.0,
        notes=(f"capital_share={share:.2f}",),
    )


@register_predicate("no_displacement_political_formation")
def no_displacement_political_formation(
    evidence: EvidenceBundle, params: PredicateParameters
) -> PredicateResult:
    del params
    if not evidence.has("political.targeting"):
        return _absence_verdict("no_displacement_political_formation", evidence)
    df = evidence.get("political.targeting").frame
    if df.height > 0:
        return PredicateResult(
            name="no_displacement_political_formation", truth=False, score=0.0,
        )
    return _absence_verdict("no_displacement_political_formation", evidence)


# ---------------------------------------------------------------------------
# Private equity (P10)
# ---------------------------------------------------------------------------


@register_predicate("pe_acquisition_contracted")
def pe_acquisition_contracted(
    evidence: EvidenceBundle, params: PredicateParameters
) -> PredicateResult:
    df_or = _series_or_unavailable(
        "private_equity.deal_count", evidence, "pe_acquisition_contracted"
    )
    if isinstance(df_or, PredicateResult):
        return df_or
    sectors = list(params["sectors"])
    threshold = float(params["threshold_pct_change"])
    df = df_or.filter(pl.col("sector").is_in(sectors))
    if df.height < 2:
        return PredicateResult(
            name="pe_acquisition_contracted", truth=None, score=0.5
        )
    baseline = df.filter(pl.col("year").is_in([2024, 2025]))
    window = df.filter(pl.col("year") >= 2026)
    base_mean = float(baseline.get_column("deal_count").mean() or 0.0)
    win_mean = float(window.get_column("deal_count").mean() or 0.0)
    if base_mean == 0:
        return PredicateResult(
            name="pe_acquisition_contracted", truth=None, score=0.5
        )
    pct = (win_mean - base_mean) / base_mean
    truth = pct <= threshold
    return PredicateResult(
        name="pe_acquisition_contracted",
        truth=truth,
        score=1.0 if truth else 0.0,
        notes=(f"pct_change={pct:.2%}", f"threshold={threshold:.2%}"),
    )


@register_predicate("corporate_practice_separation_broken")
def corporate_practice_separation_broken(
    evidence: EvidenceBundle, params: PredicateParameters
) -> PredicateResult:
    df_or = _series_or_unavailable(
        "regulatory.cpom_actions", evidence, "corporate_practice_separation"
    )
    if isinstance(df_or, PredicateResult):
        return df_or
    min_j = int(params.get("min_jurisdictions", 1))
    require_div = bool(params.get("divestiture_required", True))
    df = df_or
    if require_div and "material_divestiture" in df.columns:
        df = df.filter(pl.col("material_divestiture"))
    j = df.get_column("jurisdiction").n_unique()
    truth = j >= min_j
    return PredicateResult(
        name="corporate_practice_separation_broken",
        truth=truth,
        score=1.0 if truth else 0.0,
        notes=(f"jurisdictions={j}",),
    )


# ---------------------------------------------------------------------------
# Composite predicates (dispatched specially in scoring.py)
# ---------------------------------------------------------------------------


COMPOSITE_TYPES: frozenset[str] = frozenset({"composite_or", "composite_and"})


def is_composite(condition_type: str) -> bool:
    return condition_type in COMPOSITE_TYPES
