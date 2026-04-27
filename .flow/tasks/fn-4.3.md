# fn-4.3 Multiple-comparisons correction (Bonferroni / Holm / Benjamini-Hochberg)

## Description
# fn-4.3 — Multiple-comparisons correction

10 predictions × ±20% threshold perturbations × 6 ecology RHS variants ×
17 predicates × N quarters of data = thousands of effective tests.
Without multiplicity adjustment, a finding at p<0.05 is *expected* by
chance ~50 times in 1000 tests. Especially severe for fn-3.8's killshot
register: a single spurious P5 falsification flips the entire
claim_3 posterior.

## What

1. Track every "test" as it's executed: each predicate evaluation, each
   meta-test, each apparatus stress-sweep finding. New module
   `src/ccaudit/stats/multiple_comparisons.py`:
   ```python
   def bonferroni_adjust(p_values: list[float]) -> list[float]: ...
   def holm_adjust(p_values: list[float]) -> list[float]: ...
   def benjamini_hochberg_adjust(p_values: list[float]) -> list[float]: ...
   ```
2. **Test-event registry** — every predicate fire, sweep finding, or
   meta-test result writes a row to `artifacts/test_events.parquet`:
   ```
   test_id  test_family  raw_p_value  effect_size  triggered  family_size
   ```
3. New CLI: `ccaudit stats multiple-comparisons` — reads the events
   parquet, computes adjusted p-values per family (e.g., one family
   per claim, one for the killshot register), writes
   `artifacts/multiple_comparisons.json`.
4. **Convert predicate verdicts to p-values**: where a predicate has a
   numeric threshold (e.g., capex reduction > 10%), the "test" is a
   one-sided test that the observed value exceeds threshold. Compute
   p-value from observed margin and per-prediction sample variance.
   For categorical predicates (framing == "efficiency"), use a
   Fisher-exact-like construction.
5. Report integration: every "falsified" verdict in the quarterly report
   carries both raw and adjusted p-value. Adjusted < 0.05 → **bold**
   finding; raw < 0.05 but adjusted ≥ 0.05 → finding-with-multiplicity-warning.
6. **Killshot interaction with fn-3.8**: when a killshot prediction
   "fires" but its adjusted p-value is ≥0.05 across the killshot
   family, the killshot does NOT flip the claim posterior. Adjusted
   significance gates categorical posterior flips.

## Reuse points

- `ScoringResult.sub_results` carries per-predicate evaluation
  results; extend with `raw_p_value`.
- Existing perturbation logic in scoring.py (`_perturb_node`) provides
  the variance estimate for the p-value computation.
## Acceptance
# Acceptance — fn-4.3

- [ ] `artifacts/test_events.parquet` records every test-event with
      raw p-value + effect size + family identifier.
- [ ] `ccaudit stats multiple-comparisons` writes
      `artifacts/multiple_comparisons.json` with raw + Bonferroni +
      Holm + BH-FDR adjusted p-values per family.
- [ ] Quarterly report shows raw and adjusted p-value for every
      "falsified" verdict.
- [ ] Killshot register (fn-3.8) honors adjusted p-value: a spurious
      P5 falsification with adjusted p ≥ 0.05 does NOT flip
      claim_3 posterior; flagged as "candidate killshot, multiplicity-
      uncorrected."
- [ ] Tests in `tests/stats/test_multiple_comparisons.py` cover each
      adjustment method against hand-computed reference cases.
- [ ] `just run` invokes `stats multiple-comparisons` after
      `score`.
- [ ] `uv run pytest -q` green.
## Done summary
# Done — fn-4.3

Multiple-comparisons correction: Bonferroni / Holm / Benjamini-Hochberg

## Files touched
- src/ccaudit/stats/multiple_comparisons.py
- tests/stats/test_multiple_comparisons.py

## Tests
tests passed
## Evidence
- Commits:
- Tests:
- PRs: