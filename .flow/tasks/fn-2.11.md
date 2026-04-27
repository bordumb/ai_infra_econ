# fn-2.11 Report v2 + justfile recipes (run-free, run-keyed, run-paid, run --strict, seed-status)

## Description
# fn-2.11 — Report v2 + justfile recipes

Tie everything together: the quarterly report becomes the operator's
single pane of glass; justfile gains tier-based recipes.

## What

1. **Report v2** (`reporting/critique.py`):
   - Lead with a "Headline" block:
     - Currently falsified count: `N / 10`
     - Sources contributing: `M / 14` (with comma list of
       skipped-manual sources)
     - Claims-posterior delta: average shift in posterior across the 6
   - "Apparatus stress" section (from fn-2.9): AIC table + Sobol figs.
   - "Per-prediction drilldown" section: one row per prediction with
     status, evidence count, robustness, link to a per-prediction
     drilldown markdown at `artifacts/predictions/<id>.md` (one file per
     prediction with the predicate-by-predicate trace).
   - "Claims posterior" section (from fn-2.10): six-row table.
   - "Adversarial critique" section: existing red-team passes block,
     unchanged.
   - "Prior-art findings" section: now actually populated because
     `prior-art` runs in `just run` (this task adds the call).
   - "Atlases" section: relative-link list of HTML atlases.
2. **`prior-art` into `just run`**: add the invocation between
   `delta-audit` and `report`. Without `S2_API_KEY`, it degrades to
   "no priors fetched" with a structured `prior_art.json` placeholder.
3. **justfile recipes**:
   - `run` — fail-soft, attempt every source.
   - `run --strict` — exit non-zero if any source `status: error`.
   - `run-free` — only sources with `tier: free`.
   - `run-keyed` — `free` + `keyed`; checks `ANTHROPIC_API_KEY` /
     `S2_API_KEY` presence and warns if missing.
   - `run-paid` — adds `paid` (Pitchbook); checks `PITCHBOOK_API_KEY`.
   - `run-live` — `run-keyed` + real LLM critique passes.
   - `seed-status` — calls `ccaudit seed status`.
4. **`ccaudit ingest --tier <free|keyed|manual|paid>` filter**: add
   the `--tier` option that the recipes consume (works alongside
   `--source` and `--tag`).

## Reuse points

- `cli.py` already has `--source` and `--tag` filters; extend with
  `--tier`.
- `write_critique_report` extended with new sections.
## Acceptance
# Acceptance — fn-2.11

- [ ] `just run` produces a quarterly report whose first 30 lines
      include the headline block (falsified count, source coverage,
      claims-posterior delta).
- [ ] `artifacts/predictions/P*.md` exist (one per prediction) with
      predicate-by-predicate evaluation traces.
- [ ] Atlases linked by relative path from the report.
- [ ] `just run --strict` exits 1 when any source has `status: error`.
- [ ] `just run-free` runs with **zero** environment variables set and
      completes.
- [ ] `just run-keyed` warns clearly when `ANTHROPIC_API_KEY` is unset
      but does not error.
- [ ] `just run-paid` warns and skips when `PITCHBOOK_API_KEY` is unset.
- [ ] `prior-art` runs as part of `just run`; report's prior-art section
      is populated (or shows the "no API key" badge).
- [ ] `uv run pytest -q` green.
## Done summary
# Done — fn-2.11

Report v2 with headline + coverage + atlas links + manifest integration; justfile recipes (run-free/keyed/paid/live, seed-status, ratchet)

## Files touched
- src/ccaudit/cli.py
- src/ccaudit/reporting/critique.py
- justfile

## Tests
140 passed
## Evidence
- Commits:
- Tests:
- PRs: