"""Calibration tracking (fn-4.2): Brier score + reliability diagrams."""

from __future__ import annotations

from dataclasses import dataclass

from ccaudit.predictions.models import ScoringResult


@dataclass(frozen=True)
class ReliabilityBin:
    bin_low: float
    bin_high: float
    predicted_mean: float
    observed_freq: float
    n: int


@dataclass(frozen=True)
class CalibrationReport:
    essay_brier: float
    essay_ece: float  # expected calibration error
    bins: list[ReliabilityBin]
    n_predictions_scored: int
    essay_overconfident: bool


def evaluate_calibration(
    predictions: list[dict],
    scoring_results: dict[str, ScoringResult],
    *,
    n_bins: int = 5,
) -> CalibrationReport:
    """Brier + reliability diagram comparing essay confidences against outcomes.

    Note: at small N (≤10 predictions over 24 months), CIs are wide; the
    `n_predictions_scored` field signals when results are not yet meaningful.
    """
    pairs: list[tuple[float, int]] = []  # (essay_p_holds, observed_holds)
    for pred in predictions:
        pid = pred.get("id")
        r = scoring_results.get(pid) if pid else None
        if r is None or r.robustness == "unscoreable":
            continue
        # Essay-stated confidence = P(prediction holds). Observed = (1-falsified).
        essay_p_holds = float(pred.get("confidence", 0.5))
        observed = 0 if r.falsified else 1
        pairs.append((essay_p_holds, observed))

    if not pairs:
        return CalibrationReport(
            essay_brier=0.0, essay_ece=0.0, bins=[],
            n_predictions_scored=0, essay_overconfident=False,
        )

    brier = sum((p - o) ** 2 for p, o in pairs) / len(pairs)

    edges = [i / n_bins for i in range(n_bins + 1)]
    bins: list[ReliabilityBin] = []
    ece = 0.0
    for i in range(n_bins):
        lo, hi = edges[i], edges[i + 1]
        in_bin = [(p, o) for p, o in pairs if lo <= p < hi or (i == n_bins - 1 and p == hi)]
        if not in_bin:
            continue
        mean_p = sum(p for p, _ in in_bin) / len(in_bin)
        freq = sum(o for _, o in in_bin) / len(in_bin)
        bins.append(ReliabilityBin(
            bin_low=lo, bin_high=hi,
            predicted_mean=mean_p, observed_freq=freq, n=len(in_bin),
        ))
        ece += (len(in_bin) / len(pairs)) * abs(mean_p - freq)

    overconf = sum(b.observed_freq * b.n for b in bins) < sum(b.predicted_mean * b.n for b in bins)
    return CalibrationReport(
        essay_brier=brier, essay_ece=ece, bins=bins,
        n_predictions_scored=len(pairs), essay_overconfident=overconf,
    )


def render_calibration_report(rep: CalibrationReport) -> str:
    lines = ["# Calibration report\n"]
    if rep.n_predictions_scored < 5:
        lines.append(f"**Calibration: insufficient data (n={rep.n_predictions_scored} scored, need ≥5)**\n")
        return "\n".join(lines)
    lines.append(f"Brier score: {rep.essay_brier:.3f}")
    lines.append(f"Expected calibration error (ECE): {rep.essay_ece:.3f}")
    lines.append(f"Essay overconfident: {'YES' if rep.essay_overconfident else 'no'}\n")
    lines.append("| Bin | Predicted mean | Observed freq | n |")
    lines.append("|---|---:|---:|---:|")
    for b in rep.bins:
        lines.append(
            f"| [{b.bin_low:.2f}, {b.bin_high:.2f}) | {b.predicted_mean:.2f} | {b.observed_freq:.2f} | {b.n} |"
        )
    return "\n".join(lines) + "\n"
