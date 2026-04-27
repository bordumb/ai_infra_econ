"""Essay-drift detection (fn-3.12).

When docs/essay.md changes substantially, predictions/claims may need to
be re-derived. Track via SHA + section hashes.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


SNAPSHOT_FILENAME = "essay_snapshot.json"


@dataclass(frozen=True)
class DriftReport:
    essay_path: str
    snapshot_sha: str | None
    current_sha: str
    changed: bool
    line_count_delta: int
    drift_pct: float


def _sha256_text(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def take_snapshot(
    essay_path: Path = Path("docs/essay.md"),
    *,
    out_dir: Path = Path("config"),
    snapshot_by: str = "operator",
) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    text = essay_path.read_text(encoding="utf-8")
    payload = {
        "essay_path": str(essay_path),
        "snapshot_at": datetime.now(timezone.utc).isoformat(),
        "snapshot_by": snapshot_by,
        "essay_sha256": _sha256_text(text),
        "line_count": len(text.splitlines()),
    }
    target = out_dir / SNAPSHOT_FILENAME
    target.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return target


def diff_against_snapshot(
    essay_path: Path = Path("docs/essay.md"),
    *,
    snapshot_path: Path = Path("config/essay_snapshot.json"),
) -> DriftReport:
    if not essay_path.exists():
        return DriftReport(str(essay_path), None, "", False, 0, 0.0)
    text = essay_path.read_text(encoding="utf-8")
    current_sha = _sha256_text(text)
    current_lines = len(text.splitlines())
    if not snapshot_path.exists():
        return DriftReport(str(essay_path), None, current_sha, True, 0, 1.0)
    snap = json.loads(snapshot_path.read_text())
    snap_sha = snap.get("essay_sha256")
    snap_lines = int(snap.get("line_count", current_lines))
    delta = current_lines - snap_lines
    drift_pct = abs(delta) / max(snap_lines, 1)
    return DriftReport(
        str(essay_path), snap_sha, current_sha,
        snap_sha != current_sha, delta, drift_pct,
    )


def render_drift_report(report: DriftReport, *, max_drift: float = 0.05) -> str:
    lines = ["# Essay drift report\n"]
    lines.append(f"- Essay: `{report.essay_path}`")
    lines.append(f"- Snapshot SHA: `{report.snapshot_sha}`")
    lines.append(f"- Current SHA: `{report.current_sha}`")
    lines.append(f"- Changed: {report.changed}")
    lines.append(f"- Line count delta: {report.line_count_delta:+d}")
    lines.append(f"- Drift: {report.drift_pct:.1%}")
    if report.drift_pct > max_drift:
        lines.append(f"\n**!! Drift exceeds {max_drift:.0%}: predictions/claims may need re-derivation. !!**\n")
    return "\n".join(lines) + "\n"
