# P5_energy_realization_gap
**Tier**: 1 · **Confidence**: 0.7
**Mechanism**: sectoral_claim_a_stranded
**Window**: 2027-01-01 → 2027-12-31

## Text

Realized 2027 datacenter load in Dominion <50% of 47 GW contracted;
ERCOT energized large-load <40% of >233 GW queue.


## Score

- falsified: **False**
- p_falsified_now: 0.00
- p_falsified_by_window_end: 0.00
- robustness: robust
- evidence_used: ['grid.realized_load.dominion', 'grid.realized_load.ercot']

## Sub-predicate trace

| Predicate | Truth | Score | Notes |
|---|---|---:|---|
| `regional_load_above` | False | 0.00 | kind='realized'; matching_rows=1 |
| `regional_load_above` | False | 0.00 | kind='energized_large_load'; matching_rows=1 |

## Mechanism indicators

**Positive (consistent with mechanism):**
- drop-off concentrated in interconnection-queue stages (project withdrawals, not capacity-factor changes)
- datacenter-load forecast revisions explicitly cite hyperscaler capex changes

**Negative (suggests exogenous cause):**
- shortfall driven by exogenous transmission constraints unrelated to demand
- realization improves once supply-chain bottlenecks ease (capacity-side, not demand-side)
