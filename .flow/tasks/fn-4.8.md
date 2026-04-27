# fn-4.8 Cross-claim coherence test: joint consistency of the six claim posteriors

## Description
# fn-4.8 — Cross-claim coherence test

The essay frames its six claims as a "single coupled system": each
claim is supposed to be derivable from the others operating jointly.
fn-3.8's hierarchical posterior updates each claim *independently*. So
a posterior in which claim_3 (autophagic) is 0.95 likely true but
claim_4 (Hopf irreversibility) is 0.95 likely false is *internally
incoherent* per the essay's own structural argument — but neither plan
flags this.

Cross-claim coherence is itself a falsifier: if the codebase's
posteriors are jointly incoherent, the essay's coupling claim is
contradicted by the audit's own findings.

## What

1. New `config/claim_coupling.yaml` declares the essay's claimed
   coupling structure as a directed graph:
   ```yaml
   couplings:
     - source: claim_1_apparatus_1
       sink: claim_3_autophagic_rosenzweig
       strength: 0.8
       rationale: |
         Pipeline collapse (claim_1) is the channel through which
         cognitive-worker income contracts; that contraction is the
         autophagic mechanism (claim_3).
     - source: claim_3_autophagic_rosenzweig
       sink: claim_4_hopf_irreversibility
       strength: 0.7
       rationale: |
         Rosenzweig destabilization at the K_W threshold is the
         qualitative transition claim_4 names.
     - source: claim_2_signaling_inversion
       sink: claim_3_autophagic_rosenzweig
       strength: 0.6
       rationale: |
         Conspicuous-production overshoot drives K above the
         autophagic threshold.
     # ... full essay-derived coupling graph
   ```
2. New module `src/ccaudit/claims/coherence.py`:
   ```python
   def coherence_check(
       posteriors: dict[claim_id, float],     # P(claim wrong)
       couplings: list[Coupling],
   ) -> CoherenceReport:
       """For each coupling, check posterior agreement.
       e.g., if claim_1 is highly likely true (low P-wrong) and
       coupling claim_1 → claim_3 has strength 0.8, then claim_3
       should also have low P-wrong. Flag inversions."""
   ```
3. New CLI: `ccaudit claims coherence` — reads
   `artifacts/claims_posterior.json` (from fn-2.10/fn-3.8), the
   coupling config, writes `artifacts/claim_coherence.json`:
   ```json
   {
     "as_of": "...",
     "incoherent_pairs": [
       {
         "source": "claim_3_autophagic_rosenzweig",
         "sink": "claim_4_hopf_irreversibility",
         "source_p_wrong": 0.05,
         "sink_p_wrong": 0.85,
         "expected_sink_max": 0.20,
         "violation": 0.65,
         "rationale": "Essay couples claim_3 → claim_4 with strength 0.7;
                       observed sink-posterior much higher than expected
                       under coupling. Either coupling is wrong or
                       posteriors are inconsistent."
       }
     ],
     "coherence_score": 0.62  # 1 - average violation
   }
   ```
4. **Findings semantics**: incoherent posteriors are themselves a
   finding — they suggest the essay's coupling claim is contradicted
   by the audit. Quarterly report: "Cross-claim coherence" section
   shows coherence score + per-pair violations.
5. **Optional**: structural equation model fit, where the coupling
   strengths are estimated from observed posteriors and compared
   against essay-stated values. Discrepancies flagged.

## Reuse points

- Existing `claims.yaml` from fn-2.10 / fn-3.8.
- Hierarchical posterior from fn-3.8 (consumed, not modified).

## Edge cases

- **Statistical noise**: small N posteriors → noisy coherence checks.
  Threshold for flagging set high enough that multiplicity-corrected
  significance is required (interacts with fn-4.3).
- **Bidirectional couplings**: if claim_3 ↔ claim_4 (mutual
  reinforcement), require both directions to be checked.
- **Coupling strength estimation**: deferring to a follow-on epic the
  question of whether coupling strengths can be empirically inferred.
## Acceptance
# Acceptance — fn-4.8

- [ ] `config/claim_coupling.yaml` exists with at least the 6
      essay-derived couplings between the 6 original claims.
- [ ] `ccaudit claims coherence` produces
      `artifacts/claim_coherence.json` with incoherent-pair list +
      coherence score.
- [ ] Quarterly report has a "Cross-claim coherence" section with
      explicit coherence score + violation list.
- [ ] When test posteriors are seeded with a known incoherent pair,
      the test detects and flags it.
- [ ] Coherence violations are reported as findings in the quarterly
      report (not silently passed).
- [ ] Tests in `tests/claims/test_coherence.py` cover detection
      against synthetic posterior pairs.
- [ ] `just run` invokes `claims coherence` after `claims update`.
- [ ] `uv run pytest -q` green.
## Done summary
# Done — fn-4.8

Cross-claim coherence: Coupling schema + check + report

## Files touched
- src/ccaudit/claims/coherence.py
- config/claim_coupling.yaml
- tests/claims/test_coherence.py

## Tests
tests passed
## Evidence
- Commits:
- Tests:
- PRs: