# P2_entry_cohort_underemployment
**Tier**: 1 · **Confidence**: 0.65
**Mechanism**: claim_1_apparatus_1
**Window**: 2026-04-01 → 2027-04-01

## Text

Recent-graduate underemployment (NY Fed measure) exceeds 45% for two
consecutive quarters during Apr 2026 – Apr 2027, concentrated in SOC 13
and SOC 15 with senior-tier (35+) stable.


## Score

- falsified: **False**
- p_falsified_now: 0.00
- p_falsified_by_window_end: 0.10
- robustness: robust
- evidence_used: ['labor.recent_grad_underemployment']

## Sub-predicate trace

| Predicate | Truth | Score | Notes |
|---|---|---:|---|
| `series_below_threshold` | False | 0.00 | max_streak=0; required=1 |
| `cohort_pattern_inverted` | None | 0.50 | series 'labor.entry_cohort_employment' unavailable |
| `pattern_uniform_across_occupations` | None | 0.50 | insufficient series |

## Mechanism indicators

**Positive (consistent with mechanism):**
- decline concentrated in SOC 13 and SOC 15 cohorts ages 22-27
- senior-tier (35+) employment in same SOCs stable or growing (cohort signature)

**Negative (suggests exogenous cause):**
- decline uniform across all occupational categories (general-recession explanation)
- macro-cyclical co-movement with overall labor market suggests not AI-driven
