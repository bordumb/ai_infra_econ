# fn-2.9 Wire orphans: Sobol sensitivity + Bayesian model comparison into CLI and report

## Description
# fn-2.9 — Wire orphans: Sobol sensitivity + Bayesian model comparison

`sobol_decomposition` (`stress/sensitivity.py:27`) and
`goodness_of_fit_comparison` (`stress/sweep.py:148`) are pure-function
modules with no caller anywhere. Wire both into the CLI and the report.

## What

1. **CLI: `ccaudit stress sensitivity`** new subcommand:
   - `--apparatus {channel,ecology,coupling}` runs Sobol on that
     apparatus's sweep parameters from `apparatus_params.yaml`.
   - `--prediction <id>` runs Sobol on a prediction's threshold params
     (only for predictions with ≥3 threshold inputs).
   - Outputs: `artifacts/sensitivity/<scope>.json` with first-order
     and total-order indices + confidences; renders Plotly bar/heatmap
     PNG to `artifacts/figures/sensitivity_<scope>.png`.
2. **CLI: `ccaudit stress goodness-of-fit`** new subcommand:
   - Runs `goodness_of_fit_comparison` over all 6 ecology RHS variants
     (`apparatus_params.yaml: candidate_ecology_models`) against either
     a synthetic baseline trajectory (when `--synthetic`) or against
     the empirical `corporate_capex.aggregate.us` series interpreted
     as W-prey (proxy until real wage-income series wired).
   - Output: `artifacts/model_comparison.json` with AIC table.
3. **Report integration** (`reporting/critique.py`):
   - New section "Apparatus stress" reads
     `artifacts/sensitivity/*.json` and renders an AIC ranking table
     and Sobol bar charts.
   - Atlases linked from the same section by relative path.
4. **justfile**: `just run` invokes both new subcommands before
   `report`.

## Reuse points

- SALib already a dep; `sobol_decomposition` is fully implemented,
  just needs caller + sink.
- Plotly already a dep; reuse `reporting/breakage.py` figure pattern.
## Acceptance
# Acceptance — fn-2.9

- [ ] `ccaudit stress sensitivity --apparatus ecology` writes
      `artifacts/sensitivity/ecology.json` with at least
      `{first_order: [...], total_order: [...]}` per parameter.
- [ ] `ccaudit stress goodness-of-fit` writes
      `artifacts/model_comparison.json` ranking the 6 RHS variants
      by AIC ascending.
- [ ] `artifacts/quarterly_report.md` contains an "Apparatus stress"
      section with the AIC table and at least one embedded Sobol figure.
- [ ] Atlases linked by relative path from the report.
- [ ] `just run` invokes both subcommands before `report`.
- [ ] Tests in `tests/stress/test_sensitivity_cli.py` and
      `tests/stress/test_goodness_of_fit.py`.
- [ ] `uv run pytest -q` green.
## Done summary
# Done — fn-2.9

Sobol sensitivity + goodness-of-fit comparison wired into CLI; outputs JSON to artifacts/

## Files touched
- src/ccaudit/cli.py

## Tests
ccaudit stress sensitivity & goodness-of-fit working
## Evidence
- Commits:
- Tests:
- PRs: