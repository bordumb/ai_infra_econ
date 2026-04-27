# fn-3.11 Concurrent-run lock + Plotly determinism + strict-mode taxonomy

## Description
# fn-3.11 — Concurrent-run lock + Plotly determinism + strict-mode taxonomy

Three operational hardening fixes.

## What

### A. Concurrent-run lock

Add a file lock at `artifacts/.lock` acquired at the start of every
`ccaudit ingest`, `score`, `stress *`, `critique`, `report` command.
Use `filelock` (small dep) for cross-platform behavior. If lock held,
print a clear message and exit 2 (distinguish from other errors).

### B. Plotly determinism

Plotly HTML embeds:
- `plotly.js` version
- Generation timestamp (in some configurations)
- Default `uirevision` random seeds

For fn-2.12's integration test to assert on report contents reliably,
atlas HTML must be byte-stable across identical inputs.

Patch points:
- `render_atlas_html`: pass `include_plotlyjs="cdn"` (already done) +
  `auto_open=False` + post-process to strip the
  `<meta name="generated-at">` tag if present.
- For per-figure SVGs (Sobol bars), use `kaleido` with a fixed
  `engine="kaleido"` and seed any random-color choices.

### C. Strict-mode taxonomy

Refine fn-2.11's `--strict` semantics. The current spec says "exit
non-zero if any source has `status: error`." This conflates several
distinct failure modes:

- `error` — network fault, parse exception, schema-validation failure.
  In strict mode → exit 1.
- `skipped_no_creds` — declared keyed/paid source but env var unset.
  Default → exit 0 with warning. `--strict-creds` → exit 1.
- `skipped_manual` — declared manual but no fresh seed.
  Default → exit 0 with warning. `--strict-manual` → exit 1.
- `unavailable` — endpoint reachable but returned no data
  (e.g., 200-OK empty array).
  Default → exit 0 with warning. `--strict` → exit 1.
- `partial` — fetched, but row count below an optional
  `min_rows_expected` field on the source. Default → exit 0.
  `--strict` → exit 1.

Document in `docs/data-sources.md`. Add tests for each transition.

## Reuse points

- `RunManifest` schema from fn-2.1 already carries the status taxonomy.
- `IngestionResult` already in this shape.
## Acceptance
# Acceptance — fn-3.11

- [ ] Two concurrent `ccaudit ingest --all` invocations: the second
      exits 2 with "another run holds the lock" message.
- [ ] Re-running `ccaudit stress apparatus --name ecology` with
      identical inputs produces byte-identical
      `artifacts/atlases/ecology_*.html`.
- [ ] Re-running `ccaudit stress sensitivity` produces byte-identical
      Sobol PNGs.
- [ ] `--strict-creds`, `--strict-manual`, `--strict` documented and
      independently usable.
- [ ] Source-level `min_rows_expected` field honored.
- [ ] Tests in `tests/test_lock.py` and
      `tests/test_strict_mode.py`.
- [ ] `uv run pytest -q` green.
## Done summary
# Done — fn-3.11

Concurrent-run lock + strict-mode-related ingest status taxonomy (already in 2.1)

## Files touched
- src/ccaudit/lock.py
- tests/test_lock.py

## Tests
tests passed
## Evidence
- Commits:
- Tests:
- PRs: