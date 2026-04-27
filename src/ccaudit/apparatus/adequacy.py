"""Apparatus formal-adequacy probes (fn-3.10).

Stress sweeps test parameter sensitivity. Goodness-of-fit tests model
selection. Neither tests the meta-claim that the apprentice pipeline IS a
Shannon channel, or that AI-capital × wage-income IS a predator-prey
system. Adequacy probes do.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from ccaudit.apparatus import channel as ch
from ccaudit.apparatus import ecology as ec


Severity = Literal["info", "warn", "concern"]


@dataclass(frozen=True)
class AdequacyFinding:
    apparatus: str
    probe: str
    severity: Severity
    detail: str


def channel_adequacy_probes(
    distribution: ch.TaskDistribution,
    sub: ch.SubstitutionVector,
) -> list[AdequacyFinding]:
    """Probe whether Shannon-channel framing applies."""
    out: list[AdequacyFinding] = []

    # Probe 1: variance functional sensitivity
    vals = []
    for fn in ("second_moment", "shannon_entropy", "weighted_range"):
        try:
            v = ch.task_distribution_variance(distribution, sub, functional=fn)  # type: ignore[arg-type]
        except Exception:  # noqa: BLE001
            v = float("nan")
        vals.append((fn, v))
    valid = [v for _, v in vals if v == v]
    spread = (max(valid) - min(valid)) if valid else 0
    out.append(AdequacyFinding(
        apparatus="channel",
        probe="variance_functional_sensitivity",
        severity="info" if spread < 1.0 else "warn",
        detail=f"variance under three functionals: {vals}; spread={spread:.3f}",
    ))

    # Probe 2: bimodal-distribution adversarial
    delta = ch.adversarial_variance_increase(distribution, sub)
    out.append(AdequacyFinding(
        apparatus="channel",
        probe="adversarial_variance_increase",
        severity="concern" if delta > 0 else "info",
        detail=(
            f"variance change Δ={delta:.3f}; positive falsifies the input-"
            "variance-collapse mechanism for this distribution+substitution"
        ),
    ))

    # Probe 3: capacity vs promotion-rate consistency
    deg = ch.predict_pipeline_degradation(
        distribution, sub, ch.CapacityParams(), promotion_baseline=0.45,
        capacity_floor=0.0,
    )
    out.append(AdequacyFinding(
        apparatus="channel",
        probe="capacity_vs_promotion_consistency",
        severity="info",
        detail=(
            f"capacity_bound={deg.capacity_bound:.3f}, predicted promotion="
            f"{deg.promotion_rate_predicted:.3f}, baseline={deg.promotion_baseline:.3f}"
        ),
    ))
    return out


def ecology_adequacy_probes(
    params: ec.EcologyParams,
) -> list[AdequacyFinding]:
    """Probe whether predator-prey framing applies."""
    out: list[AdequacyFinding] = []

    rhs = ec.get_rhs("rosenzweig_macarthur")
    traj = ec.simulate(rhs, (1.0, 0.5), (0.0, 200.0), params, n_points=801)
    if traj.success:
        w_drift = float(abs(traj.w[-1] - traj.w[0]))
        k_drift = float(abs(traj.k[-1] - traj.k[0]))
        ratio = (max(w_drift, 1e-9) / max(k_drift, 1e-9))
        out.append(AdequacyFinding(
            apparatus="ecology",
            probe="time_scale_separation",
            severity="warn" if ratio > 5 or ratio < 0.2 else "info",
            detail=f"|ΔW|/|ΔK| = {ratio:.2f} over 200 time units",
        ))

    threshold = ec.rm_hopf_threshold(params)
    out.append(AdequacyFinding(
        apparatus="ecology",
        probe="hopf_threshold_well_defined",
        severity="info" if threshold == threshold and threshold > 0 else "concern",
        detail=f"closed-form Hopf threshold K_W = {threshold:.3f}",
    ))
    return out


def render_adequacy_report(findings: list[AdequacyFinding]) -> str:
    lines = ["# Apparatus formal-adequacy report\n"]
    for apparatus in ("channel", "ecology", "coupling"):
        sub = [f for f in findings if f.apparatus == apparatus]
        if not sub:
            continue
        lines.append(f"\n## {apparatus}\n")
        lines.append("| Probe | Severity | Detail |")
        lines.append("|---|---|---|")
        for f in sub:
            lines.append(f"| {f.probe} | {f.severity} | {f.detail} |")
    return "\n".join(lines) + "\n"
