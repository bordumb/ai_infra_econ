# fn-2.3 Seed subsystem and ccaudit seed CLI command

## Description
# fn-2.3 — Seed subsystem and `ccaudit seed` CLI

Several sources (ABA opinions, hyperscaler/pension press releases, ERCOT
large-load until PDF parsing lands) are realistically manual-curated. Build
the seed loader so manual sources are first-class, not a failure mode.

## What

1. Define seed layout under `data/seeds/`:
   ```
   data/seeds/
     <source_id>/
       <YYYY-MM-DD>.csv     OR    <YYYY-MM-DD>.json
       <YYYY-MM-DD>.manifest.yaml   # provenance + sha256 + as_of
   ```
   Manifest schema:
   ```yaml
   source_id: hyperscaler_press_releases
   as_of: 2026-04-15
   curator: brian.s.deely@gmail.com
   source_url: https://example.com/article
   sha256: ...
   notes: |
     Hand-extracted from earnings call transcript.
   ```
2. New `ccaudit seed` Typer command with subcommands:
   - `ccaudit seed list` → table of all seeds, source, as_of, age, sha256
   - `ccaudit seed status` → flag seeds older than the source's stated
     `cadence` (e.g., quarterly seeds older than 100 days)
   - `ccaudit seed apply` → load all seed files into DuckDB
     (calls into `data/store.py` write_records)
3. New parser registry entry per manual source format (`generic_csv_seed`,
   `generic_json_seed`) that just validates schema and emits records with
   provenance pulled from the seed manifest.
4. Wire seeds into `ingest_source`: when `source.tier == "manual"`, the
   ingest path attempts seed loading instead of HTTP fetch. Status is
   `complete` if seed exists and is fresh, `skipped_manual` (with
   reason "stale" or "missing") otherwise.

## Reuse points

- `ParseContext.provenance` already takes raw bytes for hashing; reuse
  for seed CSV files.
- Pydantic schemas in `data/schema.py` validate what each seed must shape
  to (e.g., `HyperscalerCapexRevision` for press seeds).
## Acceptance
# Acceptance — fn-2.3

- [ ] `data/seeds/` directory layout documented in `docs/data-sources.md`.
- [ ] `ccaudit seed list / status / apply` commands work.
- [ ] Manual-tier source with no seed produces `skipped_manual` status
      with reason "missing".
- [ ] Manual-tier source with stale seed produces `skipped_manual` with
      reason "stale (<n> days old, expected <cadence>)".
- [ ] One example seed shipped under `data/seeds/hyperscaler_press_releases/`
      with at least one verifiable historical capex announcement (e.g. the
      Microsoft Jan 2025 announcement).
- [ ] `ccaudit ingest --all` invokes the seed loader for manual-tier
      sources automatically.
- [ ] Tests in `tests/data/test_seeds.py` cover load + freshness +
      provenance hash.
- [ ] `uv run pytest -q` green.
## Done summary
# Done — fn-2.3

Seed subsystem + ccaudit seed list/status/apply CLI; initial seed corpus for hyperscaler press, pension press, ABA, Tencent, reskilling outcomes

## Files touched
- src/ccaudit/data/seeds.py
- src/ccaudit/cli.py
- data/seeds/*
- tests/data/test_seeds.py

## Tests
tests/data/test_seeds.py 3 passed
## Evidence
- Commits:
- Tests:
- PRs: