# P8_periphery_capital_reversal
**Tier**: 2 · **Confidence**: 0.5
**Mechanism**: sectoral_claim_f_periphery
**Window**: 2027-04-01 → 2028-04-01

## Text

During Apr 2027 – Apr 2028 ≥1 named periphery jurisdiction
(UAE, Saudi, Vietnam, India) shows visible AI-attributed capital-flow
reversal, before comparable center indicators.


## Score

- falsified: **False**
- p_falsified_now: 0.50
- p_falsified_by_window_end: 0.50
- robustness: unscoreable
- evidence_used: —

## Sub-predicate trace

| Predicate | Truth | Score | Notes |
|---|---|---:|---|
| `all_periphery_stable` | None | 0.50 | series 'capital_flows.fdi' unavailable |
| `reversal_unrelated_to_ai` | None | 0.50 | series 'capital_flows.fdi.attribution' unavailable |
