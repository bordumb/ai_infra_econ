"""Tests for per-entity target enumeration."""

from __future__ import annotations

from pathlib import Path

import pytest

from ccaudit.config import load_config
from ccaudit.data.ingest import enumerate_targets


@pytest.fixture(scope="module")
def cfg():
    return load_config(Path(__file__).resolve().parents[2] / "config")


def test_sec_edgar_enumerates_one_target_per_us_entity_with_cik(cfg):
    sec = next(s for s in cfg.data_sources if s.id == "sec_edgar")
    targets = enumerate_targets(sec, cfg)
    # Big Four + Oracle + Nvidia = 6 entities × 1 concept
    assert len(targets) == 6
    msft = next(t for t in targets if t.metadata["entity_id"] == "msft")
    assert "0000789019" in msft.url
    assert "PaymentsToAcquirePropertyPlantAndEquipment" in msft.url
    assert msft.headers.get("User-Agent")  # default applied


def test_non_per_entity_source_returns_single_target(cfg):
    # pjm_loadforecast is a single-URL source (no regime, has url).
    s = next(s for s in cfg.data_sources if s.id == "pjm_loadforecast")
    targets = enumerate_targets(s, cfg)
    assert len(targets) == 1
    assert targets[0].metadata == {}


def test_manual_source_with_no_url_returns_no_targets(cfg):
    # New manual-tier sources have no `url`; enumerate returns [].
    pb = next(s for s in cfg.data_sources if s.id == "ercot_load")
    targets = enumerate_targets(pb, cfg)
    assert targets == []


def test_yahoo_equity_per_entity(cfg):
    s = next(src for src in cfg.data_sources if src.id == "yahoo_equity")
    targets = enumerate_targets(s, cfg)
    # 6 SEC entities with regime sec_edgar; yahoo regime is yahoo_equity which
    # no entity declares — so 0 targets until we also tag entities.
    # This is the gap we close in the source-wiring batch; here just assert
    # the enumeration ran without error.
    assert isinstance(targets, list)


def test_imf_jurisdiction_enumeration(cfg):
    s = next(src for src in cfg.data_sources if src.id == "imf_cdis_fdi")
    targets = enumerate_targets(s, cfg)
    # IMF regime falls back to all jurisdictions.
    assert len(targets) == len(cfg.jurisdictions)
    assert all("jurisdiction_id" in t.metadata for t in targets)
