"""Tests for per-run history snapshots."""

from __future__ import annotations

import time
from pathlib import Path

from ccaudit.history import (
    list_history,
    make_run_id,
    prune_history,
    snapshot_artifacts,
)


def _make_artifacts(tmp_path: Path) -> Path:
    art = tmp_path / "artifacts"
    art.mkdir()
    (art / "report.md").write_text("hello")
    (art / "atlases").mkdir()
    (art / "atlases" / "x.html").write_text("<html/>")
    (art / "claims_posterior.json").write_text("{}")
    return art


def test_snapshot_copies_files(tmp_path) -> None:
    art = _make_artifacts(tmp_path)
    out = snapshot_artifacts(art, run_id="run-1")
    assert (art / "history" / "run-1" / "report.md").exists()
    assert (art / "history" / "run-1" / "atlases" / "x.html").exists()
    assert out.files_copied == 3


def test_snapshot_skips_history_self(tmp_path) -> None:
    art = _make_artifacts(tmp_path)
    snapshot_artifacts(art, run_id="run-1")
    snapshot_artifacts(art, run_id="run-2")
    # run-2 should NOT contain run-1's history snapshot recursively
    assert not (art / "history" / "run-2" / "history").exists()


def test_list_history_returns_runs(tmp_path) -> None:
    art = _make_artifacts(tmp_path)
    snapshot_artifacts(art, run_id="run-1")
    snapshot_artifacts(art, run_id="run-2")
    inventory = list_history(art)
    ids = [r["run_id"] for r in inventory]
    assert "run-1" in ids and "run-2" in ids


def test_prune_history_keeps_n(tmp_path) -> None:
    art = _make_artifacts(tmp_path)
    for i in range(5):
        snapshot_artifacts(art, run_id=f"run-{i:02d}")
    removed = prune_history(art, keep_n=2)
    assert removed == 3
    remaining = [r["run_id"] for r in list_history(art)]
    assert remaining == ["run-03", "run-04"]


def test_make_run_id_is_filesystem_safe() -> None:
    rid = make_run_id()
    assert ":" not in rid and "/" not in rid and " " not in rid
