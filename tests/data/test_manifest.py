"""Tests for RunManifest schema + coverage."""

from __future__ import annotations

from datetime import datetime, timezone

from ccaudit.data.manifest import (
    RunManifest,
    SourceRunStatus,
    compute_coverage,
)


def _status(source_id, tier, status, rows=10):  # noqa: ANN001
    return SourceRunStatus(
        source_id=source_id,
        tier=tier,
        status=status,
        fetched_at=datetime.now(timezone.utc),
        rows_written=rows,
    )


def test_compute_coverage_groups_by_tier() -> None:
    s = [
        _status("a", "free", "complete"),
        _status("b", "free", "complete"),
        _status("c", "keyed", "skipped_no_creds", rows=0),
        _status("d", "manual", "skipped_manual", rows=0),
        _status("e", "manual", "complete"),
        _status("f", "paid", "error", rows=0),
        _status("g", "hostile", "complete"),
    ]
    cov = compute_coverage(s)
    assert cov["used"] == 4
    assert cov["total"] == 7
    assert cov["by_tier"]["free"] == {"total": 2, "used": 2}
    assert cov["by_tier"]["keyed"] == {"total": 1, "used": 0}
    assert cov["by_tier"]["manual"] == {"total": 2, "used": 1}
    assert cov["skipped_manual"] == ["d"]
    assert cov["skipped_no_creds"] == ["c"]
    assert cov["errored"] == ["f"]


def test_run_manifest_serializes() -> None:
    statuses = [_status("a", "free", "complete")]
    m = RunManifest(
        run_id="r1",
        started_at=datetime.now(timezone.utc),
        finished_at=datetime.now(timezone.utc),
        git_sha="deadbeef",
        sources=statuses,
        coverage=compute_coverage(statuses),
    )
    payload = m.model_dump(mode="json")
    assert payload["run_id"] == "r1"
    assert payload["coverage"]["used"] == 1
