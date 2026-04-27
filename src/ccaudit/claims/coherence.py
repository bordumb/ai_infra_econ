"""Cross-claim coherence (fn-4.8)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass(frozen=True)
class Coupling:
    source: str
    sink: str
    strength: float
    rationale: str


@dataclass(frozen=True)
class IncoherentPair:
    source: str
    sink: str
    source_p_wrong: float
    sink_p_wrong: float
    expected_sink_max: float
    violation: float
    rationale: str


def load_couplings(path: Path | None = None) -> list[Coupling]:
    p = path or Path("config/claim_coupling.yaml")
    if not p.exists():
        return []
    raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    return [
        Coupling(
            source=c["source"], sink=c["sink"],
            strength=float(c.get("strength", 0.5)),
            rationale=c.get("rationale", ""),
        )
        for c in raw.get("couplings", [])
    ]


def coherence_check(
    posteriors: dict[str, float],
    couplings: list[Coupling],
    *,
    tolerance: float = 0.10,
) -> tuple[list[IncoherentPair], float]:
    """If A → B at strength s, expect P(B wrong) ≤ P(A wrong) + (1-s)*0.5."""
    incoherent: list[IncoherentPair] = []
    violations: list[float] = []
    for c in couplings:
        sp = posteriors.get(c.source)
        kp = posteriors.get(c.sink)
        if sp is None or kp is None:
            continue
        expected_max = sp + (1.0 - c.strength) * 0.5 + tolerance
        if kp > expected_max:
            violation = kp - expected_max
            incoherent.append(IncoherentPair(
                source=c.source, sink=c.sink,
                source_p_wrong=sp, sink_p_wrong=kp,
                expected_sink_max=expected_max,
                violation=violation,
                rationale=c.rationale[:200],
            ))
            violations.append(violation)
    if not couplings:
        return [], 1.0
    avg_violation = sum(violations) / len(couplings)
    coherence_score = max(0.0, 1.0 - avg_violation)
    return incoherent, coherence_score


def render_coherence_report(incoherent: list[IncoherentPair], score: float) -> str:
    lines = ["# Cross-claim coherence report\n"]
    lines.append(f"Coherence score: {score:.3f} (1.0 = fully coherent)\n")
    if not incoherent:
        lines.append("No incoherent pairs detected.\n")
        return "\n".join(lines)
    lines.append("\n## Incoherent pairs\n")
    lines.append("| Source | Sink | P(src wrong) | P(sink wrong) | Expected sink max | Violation |")
    lines.append("|---|---|---:|---:|---:|---:|")
    for p in incoherent:
        lines.append(
            f"| {p.source} | {p.sink} | {p.source_p_wrong:.2f} | {p.sink_p_wrong:.2f} | "
            f"{p.expected_sink_max:.2f} | {p.violation:+.2f} |"
        )
    return "\n".join(lines) + "\n"
