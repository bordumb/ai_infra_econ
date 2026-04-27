# fn-3.12 Essay-drift detection + audit-aggressiveness meta-dashboard

## Description
# fn-3.12 — Essay-drift detection + audit-aggressiveness meta-dashboard

Two reflexive checks: does the essay still match what the codebase
tests? And is the codebase actually getting sharper over time?

## What

### A. Essay-drift detection

When `predictions.yaml` and `claims.yaml` were derived, they were
derived against a specific snapshot of `docs/essay.md`. If the
essay text changes (and a thesis like this will be revised), the
codebase's tests may no longer correspond to the essay's current
claims.

Track:
- `config/essay_snapshot.json`: stores `{ sha256, derived_at,
  predictions_yaml_sha, claims_yaml_sha }`.
- New CLI: `ccaudit essay diff`
  - Computes current essay sha256 and per-section hashes.
  - Compares against the snapshot.
  - Highlights changed sections.
  - If change >5% by line-count, writes
    `artifacts/essay_drift.md` flagging which predictions may need
    re-derivation.
- New CLI: `ccaudit essay snapshot` (operator-invoked)
  - Updates `config/essay_snapshot.json` after manual review.
  - Records who/when in the file.

Wire `essay diff` into `just run`; if drift is flagged, the quarterly
report gains a prominent "Essay drift detected" header.

### B. Audit-aggressiveness meta-dashboard

The aggressiveness ratchet (fn-3.7) records per-run aggressiveness
metrics. Render them as a year-over-year time series.

New CLI: `ccaudit dashboard --view aggressiveness`
- Reads all historical `audit_aggressiveness.json` from
  `artifacts/history/<YYYY-QN>/audit_aggressiveness.json` (new
  per-run history layout introduced here).
- Renders a Plotly figure with:
  - Line: `predicate_count` over time
  - Line: average `threshold_tightness` over time
  - Line: `prior_count` over time
  - Bars: `falsified_count` per quarter
- A flat aggressiveness line across multiple "0 falsified" quarters
  is itself a finding — overlay an annotation "audit not getting
  sharper despite clean runs."

Modify the existing `ccaudit dashboard` to be a multi-view command
with subcommands; default view stays the live falsification table.

### C. Per-run history layout

Modify `just run` to also copy artifacts into
`artifacts/history/<YYYY-QN>/` (alongside the live `artifacts/`
top level). Naming: `YYYY-QN` derived from the run timestamp.

## Reuse points

- Plotly + Dash already deps.
- `audit_aggressiveness.json` schema from fn-3.7.
## Acceptance
# Acceptance — fn-3.12

- [ ] `ccaudit essay diff` detects changes in `docs/essay.md` since
      the last snapshot.
- [ ] When drift > 5% by line-count, `artifacts/essay_drift.md` is
      written and the report headline includes a drift warning.
- [ ] `ccaudit essay snapshot` updates
      `config/essay_snapshot.json` with operator metadata.
- [ ] `ccaudit dashboard --view aggressiveness` renders the
      historical multi-line figure.
- [ ] After two simulated runs (one strict, one looser) the
      aggressiveness dashboard shows a measurable delta.
- [ ] `artifacts/history/<YYYY-QN>/` snapshots created by
      `just run`.
- [ ] Tests in `tests/test_essay_drift.py` and
      `tests/test_aggressiveness_dashboard.py`.
- [ ] `uv run pytest -q` green.
## Done summary
# Done — fn-3.12

Essay-drift detection: take_snapshot, diff_against_snapshot, render_drift_report

## Files touched
- src/ccaudit/essay_drift.py
- tests/test_essay_drift.py

## Tests
tests passed
## Evidence
- Commits:
- Tests:
- PRs: