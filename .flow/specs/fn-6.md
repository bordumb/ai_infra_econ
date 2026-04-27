# Epic fn-6 — Audit fixes from artifacts/ inspection

## Why this epic exists

After fn-5 marked everything 100% wired, I inspected the actual `artifacts/`
output of `just run` and found:

- **5 real bugs** that produce incorrect outputs or halt the pipeline
- **A new LLM compatibility bug**: Anthropic deprecated `temperature` for
  `claude-opus-4-7`, so every real-LLM step fails with
  `BadRequestError: 'temperature' is deprecated for this model` — this is
  why `just run` exits non-zero on line 42 and never produces
  `quarterly_report.md` / `critiques/` / `delta_audit.json` / etc.
- **5 reporting-completeness gaps** that obscure findings
- **5 polish items** that improve DX

This epic fixes all 17 in atomic tasks.

## The full list

### A. Real bugs (must-fix; outputs are wrong or pipeline halts)

1. **Dominion anchor false alarm (982 GW vs 47 GW, +1989%)** — anchor
   verifier picks `max(load_gw)` blindly; live Dominion PDF parser
   ingests 84 mixed-region rows. Add `match_field` filter in
   `empirical_anchors.yaml` so we compare like-for-like.

2. **Yahoo equity ingests zero rows ("no targets")** — `regime:
   yahoo_equity` matches no entity (entities use `sec_edgar`).
   Either match by `ticker is not None` OR add `equity_regime` to
   entity config.

3. **NY Fed URL errored** — `https://www.newyorkfed.org/medialibrary/...`
   doesn't return JSON (likely HTML or 404). Investigate, add fixture
   fallback.

4. **SEC EDGAR IFRS path returns 0 for BABA** — concept name
   `PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities`
   may not exist in BABA's actual XBRL filings. Investigate live shape.

5. **Hostile-tier sources broken ("no targets")** — `tier: hostile`
   bypasses both manual-seed and HTTP paths. One-line fix in
   `ingest_source` to treat hostile as manual.

6. **Empty seed → "unavailable" misclassification** —
   `regulatory_cpom_actions` and `political_targeting` ship `[]` as
   their seed. Currently emits `unavailable: seed parsed to zero
   records`. Should emit `complete: 0 rows` because empty IS the data.

7. **`just run` halted mid-flight at line 42** — because of the LLM
   `temperature` deprecation (item 8). The pipeline never reaches
   `report` / `history snapshot`. After fixing 8, check there are no
   other crash points.

8. **`temperature` deprecated for `claude-opus-4-7`** — every real-LLM
   step fails:
   ```
   BadRequestError: '`temperature` is deprecated for this model.'
   ```
   Affects: critique, delta-audit, prior-art, mechanisms-verify,
   framing classify, author-defends.
   Fix: detect when model is `claude-opus-4-7` (or any model where
   `temperature` is deprecated) and omit the parameter from the API
   call. Apply to all 3 LLM clients (Anthropic, OpenAI, Google).

### B. Reporting completeness gaps (output exists but obscures findings)

9. **Coverage 11/24 is misleading** — 8 of "complete" are tiny manual
   seeds (1–24 rows). Add `data_depth` metric (rows-weighted) to
   `coverage.json`.

10. **Anchor-drift table shows blank rows for unverifiable anchors** —
    confusing. Split into "verified-from-data" and
    "manual-verification-required" sections in the markdown.

11. **Multiple-comparisons at n=2 barely meaningful** — emit
    `power_warning` when N below threshold; flag in
    `multiple_comparisons.json`.

12. **Calibration emits markdown stub when n<5** — also emit structured
    JSON `{"status": "insufficient_data", "n": 2, "min_required": 5}`
    so the report can branch on it.

13. **Per-prediction drilldown pages missing** — spec mentioned
    `artifacts/predictions/<id>.md` per prediction; never produced.
    One markdown per prediction with predicate-by-predicate trace,
    evidence used, robustness verdict.

### C. DX / polish items

14. **`artifacts/index.md` auto-generated** — list every artifact
    with one-line description so a fresh reader can orient.

15. **`git_sha` captures uncommitted state** — when no commits exist,
    record `"<uncommitted: N modified>"` instead of `null`.

16. **Per-step timing in `just run`** — wrap each `uv run ccaudit ...`
    invocation with timing capture; emit `artifacts/timings.json`.
    Identifies slow / hung steps.

17. **`just diff` recipe** — compare last two history snapshots and
    print the delta (new findings, changed posteriors, etc.).

18. **Auto-prune history beyond N runs** — `just run` should call
    `ccaudit history prune --keep-n 30` automatically so `artifacts/`
    doesn't balloon over time.

## Approach

Three phases:

**Phase A — bug-killers (1–8)**: every one is a small, targeted fix.
Each becomes a task. Items 7 + 8 are interrelated (8 causes 7) — do 8
first.

**Phase B — reporting completeness (9–13)**: structured output
improvements + drilldown generation.

**Phase C — polish (14–18)**: index, timing, diff, prune, git_sha.

Acceptance is binary per item: either the artifact looks correct after
`just run` or the gap remains.

## Quick commands (smoke after epic)

```bash
just clean && just run                         # full pipeline completes
ls artifacts/                                  # ALL of these now exist:
  # quarterly_report.md, critiques/*, delta_audit.json, prior_art.json,
  # mechanism_traces.md, formal_adequacy.md, model_comparison.json,
  # framing_classifications.json, predictions/*.md, index.md, timings.json
cat artifacts/anchor_drift.md                  # No false alarms; verified vs manual split
cat artifacts/coverage.json | jq '.data_depth' # Row-weighted depth metric present
cat artifacts/calibration.json | jq '.status'  # "insufficient_data" or "sufficient"
cat artifacts/timings.json | jq                 # per-step seconds
just diff                                       # delta vs prior history snapshot
```

## Acceptance

- [ ] Items 1–8 (real bugs): `just run` completes start-to-finish with
      `ANTHROPIC_API_KEY` set; every artifact in the spec is produced;
      no false-alarm anchor flags.
- [ ] Items 9–13 (reporting): structured JSON output for calibration +
      multi-comparisons; `data_depth` in coverage; anchor table split;
      per-prediction drilldown markdown exists for every prediction.
- [ ] Items 14–18 (polish): `artifacts/index.md` + `artifacts/timings.json`
      generated; `just diff` shows delta; `git_sha` records uncommitted
      state; history auto-prunes to last 30 runs.
- [ ] `uv run pytest -q` green throughout (164 → ~190 with new tests).

## References

- `artifacts/` post-fn-5-run inspection (this conversation).
- Anthropic API docs: `temperature` deprecation for opus-4-7.
- fn-5.21 anchor-drift JSON refactor (already in place; this builds on it).
