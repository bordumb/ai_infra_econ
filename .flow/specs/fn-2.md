# Epic fn-2 — 100% datasource ingest + complete reporting & simulation pipeline

## Overview

`just run` today wires only 1 of 14 declared data sources (SEC EDGAR), invokes
the `report` step that reads `artifacts/prior_art.json` without ever generating
it, and leaves two SciPy-grade analysis modules (`sobol_decomposition`,
`goodness_of_fit_comparison`) as orphans. Result: 9 of 10 predictions score
`unscoreable`, the quarterly report's prior-art section is always empty, and
two of the codebase's three "simulation" capabilities never run.

Goal: a single `just run` (and `just run-live` for LLM passes) that attempts
**every** declared source, produces **every** declared artifact, emits a
machine-readable run manifest with a coverage badge, and surfaces every
prediction either as scored or as explicitly "manual-source-pending."

## Scope

In:
- All 14 sources in `config/data_sources.yaml` either (a) wired to a live
  endpoint, (b) configured for a documented manual-seed workflow, or (c)
  explicitly tagged paywalled with a free substitute alongside.
- Source taxonomy (`tier: free|keyed|manual|paid`) + per-source enumerator
  generalization beyond the SEC-only `regime: sec_edgar` path.
- A `ccaudit seed` command and `data/seeds/<source>/<as_of>.csv|.yaml` layout
  for sources that require curated input.
- `artifacts/manifest.json` (per-run status of every source) and
  `artifacts/coverage.json` (sources_used/total) consumed by the report header.
- Wire orphan analyses: Sobol sensitivity (per apparatus + per ≥3-input
  prediction) and Bayesian model comparison (RM vs LV vs ratio-dependent vs
  MacArthur vs Goodwin vs Wang-Hu) into CLI + report sections.
- Net-new: claims-posterior module — Bayesian update on the essay's six
  original claims given current evidence.
- Justfile recipes: `run`, `run-free`, `run-keyed`, `run-paid`, `run-live`,
  `run --strict`, `seed-status`.

Out (follow-on epic territory):
- A real RSS+LLM press extraction pipeline (we ship curated CSV seeds first).
- A web-served dashboard beyond the existing local Dash app.
- Mocked CI run on every PR (we ship integration tests but not the CI matrix).

## Approach

1. **Source registry foundations first.** Land taxonomy + enumerator
   generalization + manifest schema + seed subsystem before wiring any new
   sources. These are the contract every later task depends on.
2. **Free sources before paid.** Wire IMF CDIS, NY Fed, NBIM, PJM, Yahoo
   (via yfinance), SEC Form D as Pitchbook substitute. Then PDF sources
   (ERCOT, Dominion, HKEX) with pdfplumber + manual-seed fallback.
3. **Manual sources are first-class.** Press releases, ABA opinions, reskilling
   outcomes ship as seeded CSVs with a `seed-status` command that flags stale
   inputs. Manual is a tier, not a failure mode.
4. **Complete the simulation surface.** Wire Sobol + goodness-of-fit; build
   claims-posterior; link atlases from the report.
5. **Failure policy: fail-soft per source, fail-loud on aggregate, opt-in
   strict mode.** Each source emits a status row; `just run` exits 0 if the
   pipeline completed; the report carries a coverage badge; CI uses
   `just run --strict` to fail any per-source error.
6. **Reproducibility.** Every artifact carries: git SHA, deps lockfile hash,
   per-source content hash, run timestamp.

## Quick commands (smoke tests after this epic)

```bash
SEC_USER_AGENT="ccaudit you@example.com" just run             # full attempt, fail-soft
just run --strict                                              # CI mode: any per-source error fails the run
just run-free                                                  # only no-key sources
just run-keyed                                                 # add S2_API_KEY, ANTHROPIC_API_KEY consumers
just run-paid                                                  # add Pitchbook etc. (gated)
uv run ccaudit seed-status                                     # which seeds are stale
cat artifacts/manifest.json | jq '.coverage'                   # e.g. {"used": 12, "total": 14, "skipped_manual": 2}
cat artifacts/quarterly_report.md | head -40                   # coverage header visible at top
uv run pytest -q tests/integration/test_full_run.py            # respx-mocked golden run
```

## Risks / dependencies

- **PDF extraction fragility**: ERCOT board decks change layout quarterly.
  Mitigation: per-source `extraction_recipe.yaml` + manual-seed fallback path
  + integration test against checked-in fixture PDFs.
- **Yahoo crumb-gating**: pinning to `yfinance` adds a heavyweight dep but is
  the only stable path. Alternative: `query1.../v8/finance/chart` for OHLC
  (no forwardPE), accept incomplete equity multiples.
- **HKEX has no XBRL**. For dual-listed names (BABA 9988, Tencent 0700),
  prefer SEC 20-F ifrs-full path. HK-only names get manual-seed only.
- **SEC 10 req/s polite limit**: shared rate-limiter across all sec_edgar
  fetches.
- **EDGAR `fy` field unreliable** (already learned in fn-1 via the YTD bug):
  group by `start` date, never by `fy`.
- **Claims-posterior module** is net-new infrastructure (not a refactor) —
  needs design before code.
- **Pitchbook is genuinely paywalled.** Free tier doesn't exist. SEC Form D
  is partial substitute. Document gap explicitly; do not pretend coverage.
- **Manual seed files drift**: need staleness check + report flag.

## Acceptance

- `just run` emits a per-source status table covering all 14 sources; no
  source silently no-ops.
- `artifacts/manifest.json` exists and includes `{source_id, tier, status,
  fetched_at, rows_written, content_hash, skip_reason}` per source.
- `artifacts/quarterly_report.md` opens with a coverage badge of the form
  "Sources contributing: 11 / 14 (3 manual-pending: <list>)".
- Every prediction in `predictions.yaml` either scores against real or
  seeded data, or is flagged `manual-source-pending` with a documented reason.
- Sobol sensitivity report exists per apparatus and per multi-input
  prediction; embedded as figures in the quarterly report.
- Bayesian model-comparison table (AIC/BIC across the 6 ecology RHS variants)
  exists as a section in the quarterly report.
- Claims-posterior artifact (`artifacts/claims_posterior.md` +
  `claims_posterior.json`) exists with a Bayesian update on the essay's six
  original claims.
- Atlases (channel/ecology/coupling) are linked from the quarterly report.
- `prior-art` runs as part of `just run` (degrades cleanly without
  `S2_API_KEY`).
- `uv run pytest -q` passes including a new
  `tests/integration/test_full_run.py` that respx-mocks every live source and
  asserts manifest shape + report coverage badge.
- `just run --strict` exits non-zero when any per-source fetch errors.
- `just run-free` works with zero environment variables set.

## References

- Prior epic context: this conversation's earlier work building ccaudit
  (fn-1-equivalent — built directly without a flow epic). Key learnings:
  EDGAR YTD-derivation, window-aware predicate semantics, per-entity
  enumeration via SourceConfig.regime.
- Repo conventions:
  - Configuration is the parameter surface; no per-source Python files.
  - Functional by default; OOP only for Pydantic schemas, Protocols, frozen
    dataclasses, context managers, Typer commands.
  - Provenance enforced on every record (`_Record` base class).
  - Predicates are pure functions registered into `PREDICATE_REGISTRY`.
- Key files to extend (not duplicate):
  - `src/ccaudit/config.py` — `SourceConfig` (add `tier`); `EntityConfig`
  - `src/ccaudit/data/ingest.py:66-105` — `enumerate_targets`
  - `src/ccaudit/data/parsers.py` — parser registry
  - `src/ccaudit/data/store.py` — DuckDB store + evidence bundle builder
  - `src/ccaudit/predictions/{conditions,scoring}.py` — predicate registry
  - `src/ccaudit/stress/{sweep,sensitivity,atlas}.py` — orphan modules
  - `src/ccaudit/reporting/{critique,breakage,dashboard}.py` — report
    composition
  - `src/ccaudit/cli.py` — Typer commands
  - `justfile` — top-level recipes
- External:
  - SEC EDGAR XBRL Frames + Company Concept APIs (us-gaap + ifrs-full).
  - IMF SDMX 2.1 / 3.0 endpoint patterns.
  - NY Fed College Labor Market data file (stable URL behind dashboard).
  - PJM Load Forecast XLSX (stable per-year URL).
  - Dominion IRP PDF (Appendix 2A datacenter table).
  - ERCOT Large Load board PDFs.
  - NBIM annual report Excel (year-by-year scrape).
  - yfinance ≥0.2.50 for crumb-handled Yahoo quotes.
  - Semantic Scholar Graph API (free key for production rates).
  - SEC Form D filings as Pitchbook substitute.
- dbt artifacts (manifest.json + run_results.json) is the design template
  for our manifest schema.

## Open questions

- Should `just run-paid` be a hard error if any paid key is missing, or
  fall back to documented free substitutes?
- Does the claims-posterior module need a Markov-chain Monte Carlo, or is
  a closed-form conjugate update sufficient given the small number of
  predictions per claim?
- Is there value in checked-in golden seed CSVs for press sources, or
  should every seed remain analyst-curated?
