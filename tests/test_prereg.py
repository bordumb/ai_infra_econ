"""Tests for pre-registration discipline."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path

import pytest
import yaml

from ccaudit import prereg


def _setup_config(tmp_path: Path) -> Path:
    cfg_dir = tmp_path / "config"
    cfg_dir.mkdir()
    preds = {
        "predictions": [
            {
                "id": "P1",
                "tier": 1,
                "confidence": 0.6,
                "text": "test",
                "mechanism": "test",
                "window": {"start": "2026-04-01", "end": "2027-04-01"},
                "falsification": {
                    "type": "composite_or",
                    "conditions": [
                        {
                            "type": "predicate",
                            "predicate": "no_qoq_capex_reduction",
                            "parameters": {"threshold_pct": -10.0},
                        }
                    ],
                },
            }
        ]
    }
    (cfg_dir / "predictions.yaml").write_text(yaml.safe_dump(preds), encoding="utf-8")
    (cfg_dir / "empirical_anchors.yaml").write_text("anchors: []", encoding="utf-8")
    return cfg_dir


def test_snapshot_writes_readonly_lock(tmp_path) -> None:
    cfg_dir = _setup_config(tmp_path)
    lock_path = prereg.snapshot(cfg_dir, snapshot_by="test")
    assert lock_path.exists()
    payload = json.loads(lock_path.read_text())
    assert payload["snapshot_by"] == "test"
    assert payload["predictions_yaml_sha256"]
    assert len(payload["predictions_frozen"]) == 1
    # File should be read-only
    mode = stat.S_IMODE(os.stat(lock_path).st_mode)
    assert mode & stat.S_IWUSR == 0


def test_snapshot_versions_when_lock_exists(tmp_path) -> None:
    cfg_dir = _setup_config(tmp_path)
    first = prereg.snapshot(cfg_dir)
    second = prereg.snapshot(cfg_dir)
    assert first != second
    assert first.exists() and second.exists()


def test_diff_detects_tightening(tmp_path) -> None:
    # For threshold_pct=-10% (predicate fires when reduction <= -10%), tighter
    # means raising the bar: -10% → -15% (require larger reduction to count).
    cfg_dir = _setup_config(tmp_path)
    prereg.snapshot(cfg_dir)
    preds = yaml.safe_load((cfg_dir / "predictions.yaml").read_text())
    preds["predictions"][0]["falsification"]["conditions"][0]["parameters"]["threshold_pct"] = -15.0
    (cfg_dir / "predictions.yaml").write_text(yaml.safe_dump(preds), encoding="utf-8")
    changes = prereg.diff(cfg_dir)
    assert len(changes) == 1
    assert changes[0].kind == "tighten"
    assert prereg.has_loosening(changes) is False


def test_diff_detects_loosening(tmp_path) -> None:
    # -10% → -8%: lowered the bar (smaller reduction now counts) → looser.
    cfg_dir = _setup_config(tmp_path)
    prereg.snapshot(cfg_dir)
    preds = yaml.safe_load((cfg_dir / "predictions.yaml").read_text())
    preds["predictions"][0]["falsification"]["conditions"][0]["parameters"]["threshold_pct"] = -8.0
    (cfg_dir / "predictions.yaml").write_text(yaml.safe_dump(preds), encoding="utf-8")
    changes = prereg.diff(cfg_dir)
    assert any(c.kind == "loosen" for c in changes)
    assert prereg.has_loosening(changes) is True


def test_render_diff_log_flags_loosen(tmp_path) -> None:
    cfg_dir = _setup_config(tmp_path)
    prereg.snapshot(cfg_dir)
    preds = yaml.safe_load((cfg_dir / "predictions.yaml").read_text())
    preds["predictions"][0]["falsification"]["conditions"][0]["parameters"]["threshold_pct"] = -8.0
    (cfg_dir / "predictions.yaml").write_text(yaml.safe_dump(preds), encoding="utf-8")
    changes = prereg.diff(cfg_dir)
    rendered = prereg.render_diff_log(changes)
    assert "LOOSEN" in rendered
