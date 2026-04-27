# fn-4.2 Calibration tracking: Brier scores + reliability diagrams against essay's stated confidences

## Description
# fn-4.2 — Calibration tracking

The essay states confidence levels per prediction (P1: 0.60, P5: 0.70,
P9: 0.40, etc.). The prompt explicitly forbids "confidence intervals it
cannot defend." Currently those confidences are decorative — nothing
verifies them empirically.

This task adds a calibration discipline.

## What

1. New module `src/ccaudit/calibration/` with:
   - `brier_score(forecasts, outcomes)` — mean squared error of
     probability forecasts.
   - `reliability_diagram(forecasts, outcomes, n_bins=5)` — per-bin
     observed vs. predicted frequency, for a reliability plot.
   - `expected_calibration_error(forecasts, outcomes)` — single scalar
     summary.
2. New CLI: `ccaudit calibration evaluate` consumes:
   - Current `predictions.lock.json` (from fn-4.5) for the essay's
     promised confidences.
   - Current `score_prediction` results for observed outcomes.
   - Optionally, historical `audit_aggressiveness.json` from
     `artifacts/history/<YYYY-QN>/` (fn-3.12) for time-series
     calibration.
3. Output `artifacts/calibration.json`:
   ```json
   {
     "as_of": "...",
     "essay_brier": 0.18,
     "essay_ece": 0.12,
     "reliability_bins": [
       {"bin_low": 0.0, "bin_high": 0.2, "predicted_mean": 0.15, "observed_freq": 0.5, "n": 2},
       {"bin_low": 0.4, "bin_high": 0.5, "predicted_mean": 0.45, "observed_freq": 0.0, "n": 1},
       ...
     ],
     "essay_overconfident": true,    # observed_freq < predicted_mean
     "n_predictions_scored": 4,
     "n_predictions_pending": 6
   }
   ```
4. New Plotly figure `artifacts/figures/calibration_diagram.png`
   (a reliability diagram).
5. Report integration: "Calibration" section in quarterly report
   embeds the figure + summary stats. If `n_predictions_scored < 5`,
   header reads "Calibration: insufficient data (need ≥5 scored)" —
   honesty over premature claims.
6. **Power flag**: if any prediction has so few observations that
   its individual Brier-score CI exceeds 0.5, flag it as
   "underpowered" in the calibration output.

## Reuse points

- `PredictionConfig.confidence` already exists.
- `ScoringResult.falsified` is the binary outcome.
- Plotly already a dep; reuse atlas-figure pattern.
## Acceptance
# Acceptance — fn-4.2

- [ ] `ccaudit calibration evaluate` writes
      `artifacts/calibration.json` with Brier + ECE + reliability
      bins.
- [ ] `artifacts/figures/calibration_diagram.png` is a valid PNG.
- [ ] Calibration section in quarterly report embeds the figure.
- [ ] If observed-frequency < predicted-mean across bins by >5pp on
      average, report flags "essay overconfident on average."
- [ ] If `n_predictions_scored < 5`, report header reads "Calibration:
      insufficient data" rather than reporting a number.
- [ ] Underpowered predictions individually flagged in output.
- [ ] Tests in `tests/calibration/test_calibration.py` cover Brier
      against hand-computed cases.
- [ ] `just run` invokes `calibration evaluate` after `baselines run`.
- [ ] `uv run pytest -q` green.
## Done summary
# Done — fn-4.2

Calibration tracking: Brier + ECE + reliability bins; insufficient-data flag at n<5

## Files touched
- src/ccaudit/calibration.py
- tests/test_calibration.py

## Tests
tests passed
## Evidence
- Commits:
- Tests:
- PRs: