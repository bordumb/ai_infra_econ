# P1_hyperscaler_capex_revision
**Tier**: 1 · **Confidence**: 0.6
**Mechanism**: claim_2_signaling_inversion
**Window**: 2026-04-01 → 2027-04-01

## Text

At least one of the Big Four hyperscalers (Microsoft, Alphabet, Meta, Amazon)
will announce a quarter-over-quarter capex reduction of >10% during
Apr 2026 – Apr 2027, framed as efficiency, with negative equity-market
reaction (>5% multiple compression) within 10 trading days.


## Score

- falsified: **False**
- p_falsified_now: 0.50
- p_falsified_by_window_end: 0.50
- robustness: unscoreable
- evidence_used: —

## Sub-predicate trace

| Predicate | Truth | Score | Notes |
|---|---|---:|---|
| `no_qoq_capex_reduction` | None | 0.50 | window still open; awaiting events |
| `positive_market_reaction` | None | 0.50 | series 'equity_multiples.forward_pe' unavailable |

## Mechanism indicators

**Positive (consistent with mechanism):**
- earnings call references competitive AI positioning above financial-discipline framing
- market reaction Granger-caused by capex-revision news, not by exogenous shock

**Negative (suggests exogenous cause):**
- earnings call frames cut as response to specific external event (tariffs, supply chain, regulation)
- concurrent industry-wide capex cut suggests exogenous driver, not firm-specific signaling
