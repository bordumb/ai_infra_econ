"""Tests for prior-art feedback loop."""

from __future__ import annotations

import json
from pathlib import Path

import yaml

from ccaudit.adversarial.feedback import merge_proposal, propose_merge


def test_propose_merge_filters_by_priority(tmp_path) -> None:
    pa = tmp_path / "prior_art.json"
    pa.write_text(json.dumps({
        "claim_evaluations": {
            "claim_x": [
                {"paper_id": "p1", "priority_strength": 0.9,
                 "rationale": "very strong substantive overlap with the claim's core mechanism"},
                {"paper_id": "p2", "priority_strength": 0.4, "rationale": "weak overlap"},
            ]
        }
    }), encoding="utf-8")
    out = tmp_path / "proposal.yaml"
    stats = propose_merge(pa, out=out, threshold=0.7)
    proposal = yaml.safe_load(out.read_text())
    assert stats["proposed"] == 1
    assert proposal["priors"][0]["citation"] == "p1"


def test_merge_proposal_appends(tmp_path) -> None:
    cfg = tmp_path / "config"
    cfg.mkdir()
    (cfg / "prior_art.yaml").write_text(
        yaml.safe_dump({
            "claims": [],
            "priors": [{"id": "existing", "citation": "x", "year": 2020,
                        "claim_summary": "...", "delta_against": []}],
        }),
        encoding="utf-8",
    )
    proposal_path = tmp_path / "proposal.yaml"
    proposal_path.write_text(
        yaml.safe_dump({"priors": [
            {"id": "new1", "citation": "n1", "year": 2026,
             "claim_summary": "x", "delta_against": ["claim_x"]}
        ]}),
        encoding="utf-8",
    )
    merge_proposal(cfg, proposal_path)
    raw = yaml.safe_load((cfg / "prior_art.yaml").read_text())
    ids = [p["id"] for p in raw["priors"]]
    assert "new1" in ids
    assert "existing" in ids
