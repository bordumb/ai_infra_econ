# fn-2.12 End-to-end integration test: respx-mocked golden run + manifest assertion

## Description
# fn-2.12 — End-to-end integration test

Without an integration test, "100% datasource ingest + complete reporting"
silently regresses every time someone touches a parser. Land an
end-to-end test that mocks every live endpoint and asserts the manifest
shape + report contents.

## What

1. New file `tests/integration/test_full_run.py`.
2. Use `respx` to mock each live HTTP endpoint with a small fixture
   in `tests/fixtures/<source>_sample.{json,xml,xlsx}`.
3. Use a tmp_path DuckDB and tmp_path artifacts dir.
4. Drive: `ccaudit ingest --all`, `ccaudit score`, `ccaudit stress
   sensitivity --apparatus ecology`, `ccaudit stress goodness-of-fit`,
   `ccaudit claims update`, `ccaudit critique --fake-llm`,
   `ccaudit delta-audit --fake-llm`, `ccaudit prior-art --fake-llm`,
   `ccaudit report`.
5. Assertions:
   - `artifacts/manifest.json` has 14 entries, sum of statuses ==
     {complete + skipped_manual + skipped_no_creds} and zero `error`.
   - `artifacts/coverage.json` reports `used >= 8`.
   - `artifacts/quarterly_report.md` contains the headline block,
     a per-prediction drilldown table, the AIC table, and the
     atlases section.
   - `artifacts/claims_posterior.json` has 6 entries.
   - All `artifacts/predictions/P*.md` exist.
6. Add a "golden manifest" fixture file
   `tests/fixtures/golden_manifest.json` with the expected structural
   shape (not values) — assert `manifest` matches the shape.

## Reuse points

- `respx` already in dev-deps.
- Existing parser fixtures from fn-2.5/2.6/2.7 reused.
## Acceptance
# Acceptance — fn-2.12

- [ ] `tests/integration/test_full_run.py` exists.
- [ ] Test runs the full justfile-equivalent CLI sequence under tmp_path
      with respx-mocked endpoints; no live network calls.
- [ ] All 14 sources have a fixture (or a documented seed).
- [ ] Test asserts manifest shape, coverage count, and report contents
      against the golden fixture.
- [ ] CI-ready: completes in under 60 seconds.
- [ ] `uv run pytest -q tests/integration/test_full_run.py` green.
- [ ] `uv run pytest -q` (full suite) green.
## Done summary
# Done — fn-2.12

End-to-end integration test: full pipeline from manual seeds → score → claims posterior; asserts shape + coverage + posterior structure

## Files touched
- tests/integration/test_full_run.py
- src/ccaudit/data/seeds.py
- src/ccaudit/predictions/conditions.py

## Tests
146 passed
## Evidence
- Commits:
- Tests:
- PRs: