"""Per-run history snapshots (fn-3.13).

After ``just run`` completes, copy the live ``artifacts/`` tree into
``artifacts/history/<run_id>/`` so the next run can overwrite live without
losing prior outputs. The live ``artifacts/`` is always the latest; the
history is append-only audit trail.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

# These directories under artifacts/ are never copied into history.
EXCLUDE_DIRS = {"history", ".lock"}


@dataclass(frozen=True)
class SnapshotResult:
    run_id: str
    snapshot_dir: Path
    files_copied: int
    bytes_copied: int


def make_run_id(now: datetime | None = None) -> str:
    """Run id: UTC ISO-ish timestamp safe for filesystem use."""
    n = now or datetime.now(timezone.utc)
    return n.strftime("%Y%m%dT%H%M%SZ")


def snapshot_artifacts(
    artifacts_dir: Path,
    *,
    run_id: str | None = None,
) -> SnapshotResult:
    """Copy current artifacts/* into artifacts/history/<run_id>/.

    Skips ``artifacts/history/`` itself and the lock file.
    """
    artifacts_dir = Path(artifacts_dir)
    if not artifacts_dir.exists():
        raise FileNotFoundError(f"no artifacts dir at {artifacts_dir}")
    rid = run_id or make_run_id()
    target = artifacts_dir / "history" / rid
    target.mkdir(parents=True, exist_ok=True)

    files_copied = 0
    bytes_copied = 0
    for entry in artifacts_dir.iterdir():
        if entry.name in EXCLUDE_DIRS or entry.name.startswith("."):
            continue
        dest = target / entry.name
        if entry.is_dir():
            shutil.copytree(entry, dest, dirs_exist_ok=True)
            for f in dest.rglob("*"):
                if f.is_file():
                    files_copied += 1
                    bytes_copied += f.stat().st_size
        else:
            shutil.copy2(entry, dest)
            files_copied += 1
            bytes_copied += entry.stat().st_size

    return SnapshotResult(
        run_id=rid, snapshot_dir=target,
        files_copied=files_copied, bytes_copied=bytes_copied,
    )


def list_history(artifacts_dir: Path) -> list[dict]:
    """Inventory of every historical run."""
    hist = artifacts_dir / "history"
    if not hist.exists():
        return []
    out = []
    for d in sorted(hist.iterdir()):
        if not d.is_dir():
            continue
        files = list(d.rglob("*"))
        out.append({
            "run_id": d.name,
            "path": str(d),
            "file_count": sum(1 for f in files if f.is_file()),
        })
    return out


def prune_history(artifacts_dir: Path, *, keep_n: int = 20) -> int:
    """Remove all but the N most recent history snapshots. Returns count removed."""
    hist = artifacts_dir / "history"
    if not hist.exists():
        return 0
    runs = sorted(d for d in hist.iterdir() if d.is_dir())
    to_remove = runs[:-keep_n] if len(runs) > keep_n else []
    for d in to_remove:
        shutil.rmtree(d)
    return len(to_remove)
