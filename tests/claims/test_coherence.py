"""Tests for cross-claim coherence."""

from __future__ import annotations

from ccaudit.claims.coherence import (
    Coupling,
    coherence_check,
    load_couplings,
    render_coherence_report,
)


def test_load_couplings_from_seed() -> None:
    out = load_couplings()
    assert any(c.source == "claim_1_apparatus_1" for c in out)


def test_coherence_check_flags_incoherent_pair() -> None:
    couplings = [Coupling(source="A", sink="B", strength=0.9, rationale="x")]
    posteriors = {"A": 0.1, "B": 0.9}  # A right, B wrong → incoherent
    incoherent, score = coherence_check(posteriors, couplings)
    assert len(incoherent) == 1
    assert incoherent[0].source == "A" and incoherent[0].sink == "B"
    assert score < 1.0


def test_coherence_check_no_violation_when_aligned() -> None:
    couplings = [Coupling(source="A", sink="B", strength=0.9, rationale="x")]
    posteriors = {"A": 0.1, "B": 0.2}  # both right → coherent
    incoherent, score = coherence_check(posteriors, couplings)
    assert incoherent == []
    assert score == 1.0


def test_render_coherence_report_no_violations() -> None:
    rep = render_coherence_report([], 1.0)
    assert "No incoherent" in rep


def test_render_coherence_report_with_violations() -> None:
    from ccaudit.claims.coherence import IncoherentPair
    pair = IncoherentPair(
        source="A", sink="B", source_p_wrong=0.1, sink_p_wrong=0.9,
        expected_sink_max=0.5, violation=0.4, rationale="x",
    )
    rep = render_coherence_report([pair], 0.6)
    assert "Incoherent" in rep
    assert "A" in rep and "B" in rep
