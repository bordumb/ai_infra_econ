"""Tests for essay drift detection."""

from __future__ import annotations

from ccaudit.essay_drift import diff_against_snapshot, take_snapshot


def test_take_snapshot_writes_json(tmp_path) -> None:
    essay = tmp_path / "essay.md"
    essay.write_text("# essay\n\nbody\n", encoding="utf-8")
    p = take_snapshot(essay, out_dir=tmp_path)
    assert p.exists()


def test_diff_unchanged_when_essay_matches_snapshot(tmp_path) -> None:
    essay = tmp_path / "essay.md"
    essay.write_text("# essay\n\nbody\n", encoding="utf-8")
    take_snapshot(essay, out_dir=tmp_path)
    rep = diff_against_snapshot(essay, snapshot_path=tmp_path / "essay_snapshot.json")
    assert rep.changed is False
    assert rep.drift_pct == 0.0


def test_diff_detects_change(tmp_path) -> None:
    essay = tmp_path / "essay.md"
    essay.write_text("v1\n", encoding="utf-8")
    take_snapshot(essay, out_dir=tmp_path)
    essay.write_text("v1\nv2\nv3\nv4\nv5\n", encoding="utf-8")
    rep = diff_against_snapshot(essay, snapshot_path=tmp_path / "essay_snapshot.json")
    assert rep.changed is True
    assert rep.line_count_delta == 4
    assert rep.drift_pct > 0.5
