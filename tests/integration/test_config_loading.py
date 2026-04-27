"""Integration test: the seed config directory parses + cross-references resolve."""

from __future__ import annotations

from pathlib import Path

import pytest

from ccaudit.config import load_config


@pytest.fixture(scope="module")
def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def test_seed_config_loads(repo_root: Path) -> None:
    cfg = load_config(repo_root / "config")
    assert len(cfg.entities) >= 4
    assert len(cfg.predictions) == 10
    assert len(cfg.prior_art.priors) > 10
    assert len(cfg.data_sources) > 5


def test_every_prediction_has_at_least_one_predicate(repo_root: Path) -> None:
    cfg = load_config(repo_root / "config")
    for pred in cfg.predictions:
        # composite_or with at least one sub-condition
        assert pred.falsification.type in {"composite_or", "composite_and", "predicate"}
        if pred.falsification.type.startswith("composite"):
            assert pred.falsification.conditions
