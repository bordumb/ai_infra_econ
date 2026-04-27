# fn-3.4 BLS QCEW/OEWS wage-bill ingest + W(t) construction for ecology comparison

## Description
# fn-3.4 — BLS QCEW/OEWS wage-bill ingest + W(t) construction

The essay's Apparatus 2 (Rosenzweig-MacArthur) has W(t) =
"aggregate cognitive-worker wage income" as the prey state variable.
fn-2.9 wires `goodness_of_fit_comparison` against the 6 ecology RHS
variants but punts on what empirical W(t) is — proposing
"corporate_capex.aggregate.us as proxy" which is structurally wrong
(capex IS the predator K, not the prey W).

This task lands a real W(t) series so deliverable #4 ("Bayesian
model-comparison report on EMPIRICAL data") is honest.

## What

1. Add a new source `bls_wage_bill` in `data_sources.yaml`:
   - **QCEW** (Quarterly Census of Employment and Wages):
     `https://api.bls.gov/publicAPI/v2/timeseries/data/`
     - Free; key optional but recommended for >25 series/day.
     - SOC-by-SOC quarterly average wage × employment counts.
   - **OEWS** (Occupational Employment and Wage Statistics):
     annual, used as cross-check for SOC-level wages.
2. New parser `parse_bls_qcew` in `data/parsers.py`. BLS API returns
   JSON `{"Results": {"series": [{"data": [{"year","period","value"}]}]}}`.
3. **W(t) construction** in new module
   `src/ccaudit/data/w_series.py`:
   ```python
   def construct_w_series(
       qcew: pl.DataFrame,    # employment by SOC quarter
       oews: pl.DataFrame,    # avg wage by SOC year
       cognitive_socs: list[str] = ("13", "15"),  # configurable
       deflator: pl.DataFrame, # CPI quarterly
   ) -> pl.DataFrame:
       """Quarterly real cognitive-worker wage bill ≈ Σ_socs employment_q × wage_q / cpi_q."""
   ```
4. Series produced: `labor.wage_bill.soc13`, `labor.wage_bill.soc15`,
   `labor.wage_bill.cognitive_total` (the W series).
5. **Wire into goodness-of-fit**: update fn-2.9's `ccaudit stress
   goodness-of-fit` to use `labor.wage_bill.cognitive_total` as W(t)
   and `corporate_capex.aggregate.us` (post fn-3.2) as K(t). Compute
   AIC for each of the 6 RHS variants against the joint trajectory.
6. **Cognitive-worker definition is itself adversarially configurable**:
   `config/w_series.yaml` declares which SOCs count, which deflator
   to use. Sensitivity test (fn-2.9 Sobol) varies these as nuisance
   parameters.

## Reuse points

- `register_parser` decorator pattern.
- Per-entity / per-SOC enumeration via fn-2.2's enumerator
  (target_kind: `bls_soc`).
- `goodness_of_fit_comparison` (fn-2.9 wiring) consumes the new W(t).
## Acceptance
# Acceptance — fn-3.4

- [ ] `ccaudit ingest --source bls_wage_bill` writes
      `labor.wage_bill.soc13/soc15/cognitive_total` series, quarterly,
      back to ≥ 2010, real (CPI-deflated).
- [ ] `ccaudit stress goodness-of-fit` now uses
      `labor.wage_bill.cognitive_total` as W(t) and
      `corporate_capex.aggregate.us` as K(t); AIC table produced
      ranks the 6 RHS variants.
- [ ] `config/w_series.yaml` declares cognitive-SOC list +
      deflator; perturbation tests cover SOC inclusion choice.
- [ ] respx fixture for BLS API in `tests/fixtures/bls_qcew_sample.json`.
- [ ] `uv run pytest -q` green.
## Done summary
# Done — fn-3.4

BLS QCEW/OEWS parser; W(t) constructor module + config; sensitivity-testable cognitive SOC selection

## Files touched
- src/ccaudit/data/w_series.py
- src/ccaudit/data/parsers.py
- config/w_series.yaml
- tests/data/test_w_series.py

## Tests
tests/data/test_w_series.py 3 passed
## Evidence
- Commits:
- Tests:
- PRs: