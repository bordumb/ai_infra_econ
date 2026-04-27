"""Run manifest schema and helpers.

Every ``ccaudit ingest`` invocation emits a ``RunManifest`` capturing per-source
status. This is the contract every downstream report consumes — coverage
badges, run-results queries, integration-test golden assertions all read it.

dbt's manifest.json + run_results.json split is the design template.
"""

from __future__ import annotations

import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


SourceStatus = Literal[
    "complete",
    "partial",
    "skipped_no_creds",
    "skipped_manual",
    "unavailable",
    "error",
]


class SourceRunStatus(_Frozen):
    """Per-source ingest result, frozen for one run."""

    source_id: str
    tier: str
    status: SourceStatus
    fetched_at: datetime
    rows_written: int = 0
    targets_attempted: int = 0
    targets_succeeded: int = 0
    content_hash: str | None = None
    skip_reason: str | None = None
    error: str | None = None
    output_series: list[str] = Field(default_factory=list)


class RunManifest(_Frozen):
    """Full manifest for one ingest run."""

    run_id: str
    started_at: datetime
    finished_at: datetime
    git_sha: str | None
    sources: list[SourceRunStatus]
    coverage: dict[str, Any]


def compute_coverage(sources: list[SourceRunStatus]) -> dict[str, Any]:
    by_tier: dict[str, dict[str, int]] = {}
    used = 0
    total_rows = 0
    rows_by_tier: dict[str, int] = {}
    skipped_manual: list[str] = []
    skipped_no_creds: list[str] = []
    errored: list[str] = []
    for s in sources:
        bucket = by_tier.setdefault(s.tier, {"total": 0, "used": 0})
        bucket["total"] += 1
        rows_by_tier[s.tier] = rows_by_tier.get(s.tier, 0) + s.rows_written
        total_rows += s.rows_written
        if s.status in {"complete", "partial"}:
            bucket["used"] += 1
            used += 1
        elif s.status == "skipped_manual":
            skipped_manual.append(s.source_id)
        elif s.status == "skipped_no_creds":
            skipped_no_creds.append(s.source_id)
        elif s.status == "error":
            errored.append(s.source_id)
    # fn-6.9: data-depth metric distinguishes deep sources from shallow seeds.
    deep_sources = [s.source_id for s in sources if s.rows_written >= 50]
    shallow_sources = [s.source_id for s in sources
                       if 0 < s.rows_written < 50]
    return {
        "used": used,
        "total": len(sources),
        "by_tier": by_tier,
        "skipped_manual": skipped_manual,
        "skipped_no_creds": skipped_no_creds,
        "errored": errored,
        "data_depth": {
            "total_rows": total_rows,
            "rows_by_tier": rows_by_tier,
            "deep_sources": deep_sources,
            "shallow_sources": shallow_sources,
        },
    }


def get_git_sha() -> str | None:
    """Return git HEAD SHA, with `-dirty[N_files]` suffix when working tree
    has uncommitted changes. When repo has no commits, return
    `<uncommitted: N modified>` so the audit trail isn't blank."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True, text=True, check=False, timeout=5,
        )
        if result.returncode == 0:
            sha = result.stdout.strip()
            try:
                status = subprocess.run(
                    ["git", "status", "--porcelain"],
                    capture_output=True, text=True, check=False, timeout=5,
                )
                if status.returncode == 0 and status.stdout.strip():
                    n = len(status.stdout.strip().splitlines())
                    return f"{sha}-dirty[{n}_files]"
            except (subprocess.SubprocessError, OSError):
                pass
            return sha
    except (subprocess.SubprocessError, OSError):
        pass
    # No commits exist: fall back to status-based marker.
    try:
        status = subprocess.run(
            ["git", "status", "--porcelain"],
            capture_output=True, text=True, check=False, timeout=5,
        )
        if status.returncode == 0:
            n = len(status.stdout.strip().splitlines())
            return f"<uncommitted: {n} modified>"
    except (subprocess.SubprocessError, OSError):
        pass
    return None


def write_manifest(
    manifest: RunManifest,
    out_dir: Path,
) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = out_dir / "manifest.json"
    coverage_path = out_dir / "coverage.json"
    payload = manifest.model_dump(mode="json")
    manifest_path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    coverage_path.write_text(
        json.dumps(manifest.coverage, indent=2, default=str), encoding="utf-8"
    )
    return manifest_path, coverage_path


def now_utc() -> datetime:
    return datetime.now(timezone.utc)
