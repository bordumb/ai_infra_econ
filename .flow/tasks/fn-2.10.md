# fn-2.10 Claims-posterior module: Bayesian update on six original claims

## Description
# fn-2.10 — Claims-posterior module

The original prompt requires a Bayesian update on each of the essay's
six original claims given current evidence. Nothing in the codebase
maps predictions → claims today. This task lands the mapping + the
Bayesian update.

## What

1. New module `src/ccaudit/claims/` with:
   - `models.py` — Pydantic `OriginalClaim` schema (id, label, prior,
     supporting_predictions, contradicting_predictions, weight_per_pred).
   - `posterior.py` — closed-form Beta-Binomial conjugate update:
     each prediction maps to one observation (falsified=0, scoreable
     and not-falsified=1, unscoreable=NA); per-claim posterior
     probability the claim is "wrong as currently stated."
2. New config file `config/claims.yaml` — six entries (one per essay
   original claim), each with a prior probability of being wrong (set
   to 0.5 absent strong reason), supporting/contradicting prediction
   IDs, and a per-prediction weight.
3. CLI: `ccaudit claims update` writes
   `artifacts/claims_posterior.json` and `artifacts/claims_posterior.md`.
4. Report integration: report v2 (fn-2.11) embeds the claims-posterior
   table as the lead "headline" section.
5. Acceptance is *not* MCMC — closed-form is sufficient given small N.
   If a claim later requires hierarchical structure, separate epic.

## Reuse points

- `score_prediction` returns `ScoringResult` with `falsified` and
  `robustness`; consume those directly.
- Pydantic schemas pattern from `predictions/models.py`.

## Mapping (initial seed for `config/claims.yaml`)

- `claim_1_apparatus_1` ← P2, P6
- `claim_2_signaling_inversion` ← P1
- `claim_3_autophagic_rosenzweig` ← P2
- `claim_4_hopf_irreversibility` ← P7
- `claim_5_double_loaded_pension` ← P3
- `claim_6_pe_credentialed` ← P10
(Cross-domain consistency check ← P4, P5, P8, P9 as priors on
`claim_4` per essay's coda.)
## Acceptance
# Acceptance — fn-2.10

- [ ] `config/claims.yaml` exists with 6 claim entries; each cross-
      references a non-empty list of prediction IDs that all exist
      in `predictions.yaml` (validated by `check-config`).
- [ ] `ccaudit claims update` writes both
      `artifacts/claims_posterior.json` and a markdown table to
      `artifacts/claims_posterior.md`.
- [ ] The markdown table shows: claim_id | prior | posterior |
      contributing_predictions | shift.
- [ ] `just run` invokes `ccaudit claims update` after `score`.
- [ ] Unit tests in `tests/claims/test_posterior.py` verify the
      conjugate update against a hand-computed reference case.
- [ ] `uv run pytest -q` green.
## Done summary
# Done — fn-2.10

Claims posterior module: Beta-Binomial conjugate update + killshot semantics; CLI ccaudit claims update

## Files touched
- src/ccaudit/claims/posterior.py
- src/ccaudit/cli.py
- config/claims.yaml
- tests/claims/test_posterior.py

## Tests
100 passed
## Evidence
- Commits:
- Tests:
- PRs: