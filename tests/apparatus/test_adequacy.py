"""Tests for apparatus adequacy probes."""

from __future__ import annotations

from ccaudit.apparatus import channel as ch
from ccaudit.apparatus import ecology as ec
from ccaudit.apparatus.adequacy import (
    channel_adequacy_probes,
    ecology_adequacy_probes,
    render_adequacy_report,
)


def test_channel_probes_return_at_least_three() -> None:
    d = ch.TaskDistribution(
        task_ids=("a", "b", "c", "d"),
        weights=(0.4, 0.3, 0.2, 0.1),
        skill_content=(0.1, 0.4, 0.55, 0.95),
    )
    sub = ch.SubstitutionVector(task_ids=d.task_ids, alpha=(0.5,) * 4)
    out = channel_adequacy_probes(d, sub)
    assert len(out) >= 3


def test_ecology_probes_return_findings() -> None:
    p = ec.EcologyParams(K_W=4.0, a=0.5, h=0.6, b=0.4, m=0.2, r=1.0)
    out = ecology_adequacy_probes(p)
    assert len(out) >= 1


def test_render_adequacy_table() -> None:
    d = ch.TaskDistribution(
        task_ids=("a",), weights=(1.0,), skill_content=(0.5,),
    )
    sub = ch.SubstitutionVector(task_ids=("a",), alpha=(0.0,))
    findings = channel_adequacy_probes(d, sub)
    rep = render_adequacy_report(findings)
    assert "channel" in rep
    assert "Probe" in rep
