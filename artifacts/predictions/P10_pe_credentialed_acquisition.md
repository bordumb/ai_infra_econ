# P10_pe_credentialed_acquisition
**Tier**: 1 · **Confidence**: 0.7
**Mechanism**: claim_6_pe_form
**Window**: 2026-04-01 → 2028-04-01

## Text

PE acquisition activity in credentialed-services sectors continues at
>2024–2025 baseline rates through Apr 2026 – Apr 2028 with realized
IRRs in 14–18% range.


## Score

- falsified: **False**
- p_falsified_now: 0.50
- p_falsified_by_window_end: 0.50
- robustness: unscoreable
- evidence_used: —

## Sub-predicate trace

| Predicate | Truth | Score | Notes |
|---|---|---:|---|
| `pe_acquisition_contracted` | None | 0.50 | — |
| `corporate_practice_separation` | None | 0.50 | series 'regulatory.cpom_actions' unavailable |

## Mechanism indicators

**Positive (consistent with mechanism):**
- PE acquisition activity in credentialed services exceeds 2024-2025 baseline
- deal narratives reference credential-gatekeeping rent capture

**Negative (suggests exogenous cause):**
- acquisitions driven by aggregator-of-aggregators consolidation logic, not credential rent
- IRRs converge to broader PE benchmark suggesting no credentialed-rent premium
