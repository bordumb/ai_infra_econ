"""Bayesian update on the essay's six original claims.

Closed-form Beta-Binomial conjugate update is sufficient given the small
prediction-per-claim count. Killshot semantics + cross-domain meta-tests
are layered on in fn-3.8.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from ccaudit.predictions.models import ScoringResult


@dataclass(frozen=True)
class ClaimPosterior:
    claim_id: str
    label: str
    prior_wrong: float
    posterior_wrong: float
    contributing_predictions: dict[str, str]  # pred_id -> outcome
    killshot_active: list[str]
    notes: str


def load_claims(path: Path | None = None) -> list[dict[str, Any]]:
    p = path or Path("config/claims.yaml")
    if not p.exists():
        return []
    return list((yaml.safe_load(p.read_text(encoding="utf-8")) or {}).get("claims", []))


def update_claim(
    claim: dict[str, Any],
    scoring_results: dict[str, ScoringResult],
    *,
    meta_results: dict[str, bool] | None = None,
    counter_evidence: dict[str, int] | None = None,
    counter_evidence_weight: float = 0.5,
) -> ClaimPosterior:
    """Update one claim's posterior from prediction outcomes + counter-evidence.

    Falsified prediction → claim more likely wrong (raises P(wrong)).
    Not-falsified-and-scoreable → claim more likely right (lowers P(wrong)).
    Counter-evidence (rows from `tier: hostile` sources matched to this claim)
        → reduces P(wrong) further; each row contributes ``counter_evidence_weight``
        to beta (the "claim is right" side).
    Unscoreable → no contribution.

    Killshot: if any killshot prediction is falsified, posterior_wrong → ~1.0
    regardless of other evidence.
    """
    prior_wrong = float(claim.get("prior_wrong", 0.5))
    supporting = claim.get("supporting_predictions", {}) or {}
    killshots = list(claim.get("killshot_predictions", []) or [])
    meta_results = meta_results or {}
    counter_evidence = counter_evidence or {}

    # Killshot check first.
    killshot_active: list[str] = []
    for ks in killshots:
        if ks.startswith("meta:"):
            meta_id = ks.removeprefix("meta:")
            if meta_results.get(meta_id, False):
                killshot_active.append(ks)
        elif ks in scoring_results and scoring_results[ks].falsified:
            killshot_active.append(ks)

    if killshot_active:
        return ClaimPosterior(
            claim_id=claim["id"],
            label=claim.get("label", claim["id"]),
            prior_wrong=prior_wrong,
            posterior_wrong=0.95,
            contributing_predictions={k: "killshot" for k in killshot_active},
            killshot_active=killshot_active,
            notes="killshot fired",
        )

    # Beta-Binomial: prior alpha/beta from prior_wrong; each scoreable
    # prediction adds to the count of "wrong" or "right" observations
    # weighted by its mapping coefficient.
    alpha = prior_wrong * 4.0  # weak prior (4 effective trials)
    beta = (1.0 - prior_wrong) * 4.0
    contributing: dict[str, str] = {}
    for pred_id, weight in supporting.items():
        result = scoring_results.get(pred_id)
        if result is None:
            continue
        if result.robustness == "unscoreable":
            contributing[pred_id] = "unscoreable"
            continue
        if result.falsified:
            alpha += float(weight)
            contributing[pred_id] = "falsified"
        else:
            beta += float(weight)
            contributing[pred_id] = "not_falsified"

    # Counter-evidence: hostile-tier rows matched to this claim push beta up.
    counter_n = sum(counter_evidence.values())
    if counter_n:
        beta += counter_n * counter_evidence_weight
        contributing["__counter_evidence__"] = f"{counter_n} rows × {counter_evidence_weight}"

    posterior_wrong = alpha / (alpha + beta)
    return ClaimPosterior(
        claim_id=claim["id"],
        label=claim.get("label", claim["id"]),
        prior_wrong=prior_wrong,
        posterior_wrong=posterior_wrong,
        contributing_predictions=contributing,
        killshot_active=[],
        notes=f"alpha={alpha:.2f} beta={beta:.2f} counter={counter_n}",
    )


def collect_counter_evidence(
    claim_id: str,
    series_lookup,  # callable: series_name -> pl.DataFrame
    *,
    sources_with_bias: list,  # list of (source_id, bias, series_names) tuples
) -> dict[str, int]:
    """For a given claim, count counter-evidence rows from anti_essay sources."""
    # Heuristic mapping: claim_id-stem matches series_name substrings.
    claim_stem = claim_id.replace("claim_", "").split("_", 1)[-1]
    matches: dict[str, int] = {}
    for source_id, bias, series_list in sources_with_bias:
        if bias != "anti_essay":
            continue
        for series in series_list:
            df = series_lookup(series)
            if df is None or getattr(df, "is_empty", lambda: True)():
                continue
            # Naive match: any series tagged as counter_evidence counts toward
            # whichever claim's stem appears in the series name.
            if "counter_evidence" in series:
                # Always count; simple aggregator. More refined claim mapping
                # would live in claims.yaml as a counter_sources field.
                matches[source_id] = matches.get(source_id, 0) + df.height
    return matches


def render_posterior_report(posteriors: list[ClaimPosterior]) -> str:
    lines = ["# Claims posterior\n"]
    lines.append(f"_Generated {datetime.now(timezone.utc).isoformat(timespec='seconds')}_\n\n")
    flipped = [p for p in posteriors if p.killshot_active]
    if flipped:
        lines.append(f"**Killshot active: {[p.claim_id for p in flipped]}**\n\n")
    lines.append("| Claim | Prior P(wrong) | Posterior P(wrong) | Δ | Contributing | Killshot |")
    lines.append("|---|---:|---:|---:|---|---|")
    for p in posteriors:
        delta = p.posterior_wrong - p.prior_wrong
        contrib = ", ".join(f"{k}:{v}" for k, v in p.contributing_predictions.items()) or "—"
        ks = ", ".join(p.killshot_active) or "—"
        lines.append(
            f"| {p.label} | {p.prior_wrong:.2f} | {p.posterior_wrong:.2f} | {delta:+.2f} | {contrib} | {ks} |"
        )
    return "\n".join(lines) + "\n"
