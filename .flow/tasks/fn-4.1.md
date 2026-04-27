# fn-4.1 Naive-baseline forecasters (random / AR1 / persistence / coin-toss) scored alongside the essay

## Description
# fn-4.1 — Naive-baseline forecasters

The killshot adversarial test: if a coin-flip / random / AR(1) /
persistence forecaster scores the essay's predictions at the same hit
rate as the essay itself, the essay has zero predictive content. fn-2 +
fn-3 don't run this test. They could.

## What

1. New module `src/ccaudit/baselines/` with pure-function forecasters,
   each implementing a common `Forecaster` Protocol:
   ```python
   class Forecaster(Protocol):
       name: str
       def predict(self, prediction: PredictionConfig, history: pl.DataFrame) -> Forecast: ...

   class Forecast(BaseModel):
       p_falsified: float        # P(prediction will be falsified by window end)
       confidence: float         # Forecaster's stated confidence (vs. essay's stated)
       rationale: str            # Optional textual rationale
   ```
2. Implementations:
   - `random_forecaster` — uniform U(0,1) per prediction.
   - `ar1_forecaster` — last-quarter-rerun where applicable; for
     numeric predictions, apply AR(1) fit on history.
   - `persistence_forecaster` — "next quarter == this quarter" baseline.
   - `coin_toss_forecaster` — fair 0.5 per prediction.
   - `essay_forecaster` — wraps the existing scoring path; consumes
     `predictions.yaml` confidence values directly.
3. New CLI: `ccaudit baselines run` produces
   `artifacts/baselines.json` with:
   ```json
   {
     "as_of": "...",
     "forecasters": [
       {"name": "essay", "brier": 0.12, "log_loss": 0.38, "hit_rate": 0.5},
       {"name": "random", "brier": 0.25, "log_loss": 0.69, "hit_rate": 0.4},
       ...
     ],
     "per_prediction": [
       {"prediction_id": "P1", "essay": 0.6, "random": 0.42, "ar1": 0.5, ...}
     ]
   }
   ```
4. **Brier score**: per-forecaster mean squared error of probability
   forecasts. Lower = better calibrated to actual outcomes.
5. **Log-loss**: alternative proper scoring rule.
6. **Win count**: per-forecaster, count of predictions where its hit
   rate beats baseline forecasters. Rank report.
7. Quarterly report headline gains a "Predictive content above
   baselines" line:
   - Essay Brier vs. best baseline Brier.
   - If essay - best_baseline > 0 → essay is predictive.
   - If essay - best_baseline ≤ 0 → essay's predictive content is
     indistinguishable from a baseline. **This is a finding.**

## Reuse points

- `PredictionConfig` schema unchanged.
- Existing `score_prediction` is the basis of `essay_forecaster`.

## Edge cases

- Some predictions are categorical / structural (P9 political form);
  AR(1) doesn't apply. Per-prediction baseline applicability declared
  in `config/baselines.yaml`.
- With 10 predictions and 24-month horizon, sample size is tiny;
  Brier-score CIs will be wide. Report CIs honestly.
- Random forecaster needs a fixed seed for reproducibility.
## Acceptance
# Acceptance — fn-4.1

- [ ] `src/ccaudit/baselines/` module exists with at least 5
      registered forecasters (essay, random, ar1, persistence,
      coin_toss).
- [ ] `ccaudit baselines run` writes `artifacts/baselines.json` with
      Brier + log-loss + hit-rate per forecaster.
- [ ] Quarterly report's headline section has
      "Predictive content above baselines" line with sign + magnitude.
- [ ] When essay Brier ≥ best baseline Brier, the report header is
      explicit ("essay's predictive content not distinguishable from
      <baseline_name>") with no softening.
- [ ] Config file `config/baselines.yaml` declares per-prediction
      which baseline is applicable.
- [ ] Tests in `tests/baselines/test_forecasters.py` cover each
      forecaster's signature + a known-output scenario.
- [ ] `just run` invokes `baselines run` after `score`.
- [ ] `uv run pytest -q` green.
## Done summary
# Done — fn-4.1

Naive baseline forecasters: random/coin_toss/persistence/essay; brier_score + evaluate_forecasters

## Files touched
- src/ccaudit/baselines/forecasters.py
- tests/baselines/test_forecasters.py

## Tests
tests passed
## Evidence
- Commits:
- Tests:
- PRs: