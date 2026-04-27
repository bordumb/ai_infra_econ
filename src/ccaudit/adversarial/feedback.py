"""Prior-art feedback loop (fn-3.9).

After ``ccaudit prior-art`` runs, parse high-priority discoveries and
propose them for merge into config/prior_art.yaml. Operator-gated.
"""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml


def propose_merge(
    prior_art_json: Path,
    *,
    out: Path,
    threshold: float = 0.7,
    cap: int = 5,
) -> dict[str, int]:
    """Read artifacts/prior_art.json, propose new priors meeting `threshold`."""
    payload = json.loads(prior_art_json.read_text(encoding="utf-8"))
    claim_evals = payload.get("claim_evaluations", {})
    proposed: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for claim_id, evals in claim_evals.items():
        for ev in evals:
            if ev.get("priority_strength", 0) < threshold:
                continue
            if len(ev.get("rationale", "")) < 30:
                continue
            paper_id = ev["paper_id"]
            if paper_id in seen_ids:
                continue
            seen_ids.add(paper_id)
            proposed.append({
                "id": f"discovered_{paper_id[:12]}",
                "citation": paper_id,
                "year": int(datetime.now(timezone.utc).year),
                "claim_summary": ev.get("rationale", "")[:280],
                "delta_against": [claim_id],
                "discovered_in_quarter": datetime.now(timezone.utc).strftime("%Y-Q%m"),
            })
            if len(proposed) >= cap:
                break
        if len(proposed) >= cap:
            break
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(yaml.safe_dump({"priors": proposed}, sort_keys=False), encoding="utf-8")
    return {"proposed": len(proposed), "threshold": threshold}


def merge_proposal(config_dir: Path, proposal_path: Path, *, backup: bool = True) -> Path:
    pa_path = config_dir / "prior_art.yaml"
    raw = yaml.safe_load(pa_path.read_text(encoding="utf-8"))
    proposal = yaml.safe_load(proposal_path.read_text(encoding="utf-8")) or {}
    backup_path = pa_path
    if backup:
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
        backup_path = pa_path.with_suffix(f".bak.{ts}.yaml")
        shutil.copy(pa_path, backup_path)
    existing_ids = {p["id"] for p in raw.get("priors", [])}
    for new in proposal.get("priors", []):
        if new["id"] in existing_ids:
            continue
        raw.setdefault("priors", []).append(new)
    pa_path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")
    return backup_path
