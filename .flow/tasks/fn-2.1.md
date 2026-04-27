# fn-2.1 Source taxonomy + manifest schema + per-source status emission

## Description
# fn-2.1 — Source taxonomy + manifest schema + per-source status emission

Foundation task. Everything else in fn-2 depends on the contract this lands.

## What

1. Add `tier: Literal["free","keyed","manual","paid"]` to `SourceConfig`
   in `src/ccaudit/config.py`. Backfill all 14 sources in
   `config/data_sources.yaml` with the right tier.
2. Define `RunManifest` Pydantic schema (new module
   `src/ccaudit/data/manifest.py`):
   ```python
   class SourceRunStatus(_Frozen):
       source_id: str
       tier: str
       status: Literal["complete","partial","skipped_no_creds",
                       "skipped_manual","unavailable","error"]
       fetched_at: datetime
       rows_written: int
       targets_attempted: int
       targets_succeeded: int
       content_hash: str | None
       skip_reason: str | None
       error: str | None
       output_series: list[str]

   class RunManifest(_Frozen):
       run_id: str
       started_at: datetime
       finished_at: datetime
       git_sha: str | None
       sources: list[SourceRunStatus]
       coverage: dict  # {used:int, total:int, by_tier:dict}
   ```
3. Update `IngestionResult` to carry the new status taxonomy (add
   `skipped_no_creds`, `skipped_manual`).
4. New CLI step inside `cli.py: ingest`: after `ingest_all`, render a
   `RunManifest`, write to `artifacts/manifest.json`, write a tidy
   `artifacts/coverage.json` summary.
5. Centralized credential probe: small helper `probe_credentials(source)`
   that returns `(ready: bool, reason: str | None)` based on
   `source.user_agent_env` / `source.auth_env` presence. Manual-tier sources
   return `skipped_manual` immediately; keyed/paid sources without creds
   return `skipped_no_creds`.

## Why now

- Every later task emits status into this manifest; without the schema,
  the report has no contract to render against.
- Without the tier taxonomy, `just run-free` / `just run-keyed` recipes
  can't filter sources.

## Reuse points

- `src/ccaudit/config.py` `_Frozen` base + existing `IngestionResult`
  pattern in `src/ccaudit/data/ingest.py`.
- `git rev-parse HEAD` via `subprocess` for `git_sha` (no extra dep).
- dbt's manifest.json + run_results.json split is the design template.
## Acceptance
# Acceptance — fn-2.1

- [ ] `SourceConfig.tier` field exists and is one of free/keyed/manual/paid.
- [ ] All 14 entries in `config/data_sources.yaml` declare a tier.
- [ ] `src/ccaudit/data/manifest.py` exists with `RunManifest` +
      `SourceRunStatus` Pydantic schemas.
- [ ] `IngestionResult.status` accepts `skipped_no_creds` and
      `skipped_manual`.
- [ ] `uv run ccaudit ingest --all` writes
      `artifacts/manifest.json` and `artifacts/coverage.json`.
- [ ] `cat artifacts/manifest.json | jq '.coverage'` returns
      `{used: <int>, total: 14, by_tier: {...}}`.
- [ ] Sources with `tier: manual` and no seeds present return status
      `skipped_manual` (not `unavailable`).
- [ ] Sources with `tier: keyed`/`paid` whose `auth_env` is unset return
      `skipped_no_creds` (not `error`).
- [ ] Tests added in `tests/data/test_manifest.py` covering status
      taxonomy + coverage computation.
- [ ] `uv run pytest -q` green.
## Done summary
# Done — fn-2.1

Source taxonomy + manifest schema + per-source status

## Files touched
- src/ccaudit/config.py
- src/ccaudit/data/manifest.py
- src/ccaudit/data/ingest.py
- src/ccaudit/data/seeds.py
- src/ccaudit/data/schema.py
- config/data_sources.yaml
- tests/data/test_manifest.py

## Tests
tests/data/test_manifest.py 4 passed
## Evidence
- Commits:
- Tests:
- PRs: