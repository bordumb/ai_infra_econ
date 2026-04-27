# P3_pension_mag7_trim_cascade
**Tier**: 2 · **Confidence**: 0.55
**Mechanism**: claim_5_double_loaded
**Window**: 2027-04-01 → 2028-04-01

## Text

During Apr 2027 – Apr 2028 ≥3 major OECD funds beyond NBIM publicly
announce reduction of mega-cap-tech concentration to below benchmark,
framed as risk management; ≥1 announcement coincident with a
hyperscaler capex revision.


## Score

- falsified: **False**
- p_falsified_now: 0.00
- p_falsified_by_window_end: 0.07
- robustness: robust
- evidence_used: —

## Sub-predicate trace

| Predicate | Truth | Score | Notes |
|---|---|---:|---|
| `pension_underweight_count` | None | 0.50 | qualifying_funds=0; required=3; window open; awaiting events |
| `announcement_coincidence_required` | False | 0.00 | — |

## Mechanism indicators

**Positive (consistent with mechanism):**
- framing explicitly cites AI-concentration risk as rationale
- trim coincides within 90 days of a hyperscaler capex revision

**Negative (suggests exogenous cause):**
- framed as routine rebalancing or asset-allocation review
- preceded by exogenous regulatory mandate to reduce concentration
