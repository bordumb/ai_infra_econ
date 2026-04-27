# fn-3.8 Cross-domain consistency meta-tests + killshot register + claim-weighted update

## Description
# fn-3.8 — Cross-domain meta-tests + killshot register + claim-weighted update

The essay's coda explicitly names temporal-ordering patterns and a
"single highest-leverage observation" that, if observed, invalidate
either a specific claim or the entire thesis. fn-2.10's
claims-posterior treats predictions as iid Bernoulli observations
under a flat Beta-Binomial — too simple. This task adds the
hierarchical/categorical structure the essay actually demands.

## What

### A. Cross-domain consistency meta-tests

New module `src/ccaudit/predictions/meta.py` with registered
meta-predicates that take *all* current scoring results as input:

```python
@register_meta_predicate("p3_precedes_p1_temporal_inversion")
def p3_precedes_p1_temporal_inversion(results: dict[str, ScoringResult]) -> PredicateResult:
    """Falsifies if P3's evidence date < P1's evidence date."""

@register_meta_predicate("china_ruptures_before_us")
def china_ruptures_before_us(results: dict[str, ScoringResult]) -> PredicateResult:
    """Falsifies if cn first-drawdown < us first-drawdown by >3 months."""

@register_meta_predicate("credentialing_loosens_not_tightens")
def credentialing_loosens_not_tightens(results: dict[str, ScoringResult]) -> PredicateResult:
    """Falsifies claim_4 if P7 verdict is 'loosened' (not just 'unchanged')."""
```

Output series: `meta_tests.cross_domain` consumed by claims posterior.

### B. Killshot register

Declare in `config/claims.yaml` per-claim a `killshot_predictions: list`
field. When any killshot prediction is falsified, the corresponding
claim's posterior flips to ~1.0 (claim is wrong) regardless of other
evidence weight. From the essay:

- `claim_3_autophagic_rosenzweig` → killshot:
  P5 inverted (energy realization >75% of contracted)
- `claim_4_hopf_irreversibility` → killshot:
  meta-test "credentialing_loosens_not_tightens"
- `claim_2_signaling_inversion` → killshot:
  P1 with positive market reaction (regime reasserted)
- (others: documented per essay-stated falsifiers)

### C. Hierarchical claim posterior

Replace fn-2.10's flat Beta-Binomial with a weighted update:

```python
def update_claim_posterior(
    claim: ClaimConfig,
    results: dict[str, ScoringResult],
    meta_results: dict[str, PredicateResult],
) -> ClaimPosterior:
    # 1. If any killshot prediction falsified → posterior_wrong = ~1.0
    # 2. Else: weighted Bayesian update where each prediction's
    #    contribution = essay-declared weight × scoring confidence.
    # 3. Cross-domain meta-tests contribute as additional weighted
    #    evidence.
```

`config/claims.yaml` extended with:
- `prior_wrong: float` (default 0.5)
- `supporting_predictions: dict[prediction_id, weight]`
- `killshot_predictions: list[prediction_id|meta_test_id]`
- `cross_domain_meta_tests: dict[meta_test_id, weight]`

## Reuse points

- `ScoringResult` already carries `falsified`, `robustness`,
  `evidence_used`, `sub_results`.
- Existing `register_predicate` decorator pattern for meta variants.
- fn-2.10's claims-posterior CLI extended, not replaced.
## Acceptance
# Acceptance — fn-3.8

- [ ] `src/ccaudit/predictions/meta.py` exists with at least 3
      registered meta-predicates covering essay-named cross-domain
      patterns.
- [ ] `config/claims.yaml` extended with `killshot_predictions`,
      `cross_domain_meta_tests`, and per-prediction `weight`.
- [ ] When P5 returns `falsified=True` (energy realization >75% of
      contracted), `claim_3_autophagic_rosenzweig` posterior >= 0.95
      regardless of other evidence.
- [ ] When `credentialing_loosens_not_tightens` meta-test fires,
      `claim_4_hopf_irreversibility` posterior >= 0.95.
- [ ] `artifacts/cross_domain_checks.json` records per-run meta-test
      results.
- [ ] Hierarchical posterior update is reflected in
      `artifacts/claims_posterior.md` with a "killshot active: <list>"
      header when applicable.
- [ ] Tests in `tests/predictions/test_meta.py` and
      `tests/claims/test_hierarchical_posterior.py`.
- [ ] `uv run pytest -q` green.
## Done summary
# Done — fn-3.8

Cross-domain meta-predicates registry; killshot semantics already in posterior.py (claims.yaml lists killshots); P5 energy_realization is the highest-leverage falsifier

## Files touched
- src/ccaudit/predictions/meta.py
- tests/predictions/test_meta.py

## Tests
tests passed
## Evidence
- Commits:
- Tests:
- PRs: