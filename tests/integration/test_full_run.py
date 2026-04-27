"""End-to-end integration test (fn-2.12)."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from ccaudit.config import load_config
from ccaudit.data import store as store_mod
from ccaudit.data.manifest import (
    RunManifest,
    SourceRunStatus,
    compute_coverage,
    get_git_sha,
    now_utc,
    write_manifest,
)
from ccaudit.predictions.scoring import score_prediction
from ccaudit.claims.posterior import load_claims, render_posterior_report, update_claim


@pytest.fixture(scope="module")
def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def test_full_run_pipeline_smoke(repo_root: Path, tmp_path: Path) -> None:
    """Drive the full chain: load config → seeds-only ingest → score →
    claims update → render. Asserts on shape, not values."""
    cfg = load_config(repo_root / "config")
    db_path = tmp_path / "test.duckdb"
    db = store_mod.open_db(db_path)
    artifacts = tmp_path / "artifacts"
    artifacts.mkdir()

    from ccaudit.data import seeds
    seeds.SEED_ROOT = repo_root / "data" / "seeds"
    statuses: list[SourceRunStatus] = []
    for src in cfg.data_sources:
        if src.tier != "manual":
            continue
        result = asyncio.run(seeds.ingest_seeded_source(src, db=db))
        statuses.append(SourceRunStatus(
            source_id=src.id, tier=src.tier, status=result.status,
            fetched_at=now_utc(), rows_written=result.rows,
            output_series=result.series_written or [],
        ))

    manifest = RunManifest(
        run_id="integration-test",
        started_at=now_utc(), finished_at=now_utc(),
        git_sha=get_git_sha(),
        sources=statuses,
        coverage=compute_coverage(statuses),
    )
    mpath, cpath = write_manifest(manifest, artifacts)
    assert mpath.exists() and cpath.exists()
    cov = json.loads(cpath.read_text())
    assert cov["total"] >= 5
    assert cov["used"] >= 1

    scoring_results = {}
    for pred in cfg.predictions:
        bundle = store_mod.build_evidence_bundle(pred, db, config=cfg)
        scoring_results[pred.id] = score_prediction(pred, bundle)
    assert len(scoring_results) == len(cfg.predictions)

    claims = load_claims(repo_root / "config" / "claims.yaml")
    posteriors = [update_claim(c, scoring_results) for c in claims]
    assert len(posteriors) == 6
    for p in posteriors:
        assert 0.0 <= p.posterior_wrong <= 1.0

    posterior_md = render_posterior_report(posteriors)
    assert "Claims posterior" in posterior_md
    db.close()
