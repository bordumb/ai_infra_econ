# Epic fn-3 — Adversarial sharpness + technical correctness gaps fn-2 misses

## Overview

fn-2 wires data ingest and reporting completeness. It produces a polished
quarterly report. **It does not actually adversarially test the essay** in
the discipline the prompt names ("when the codebase comes up clean,
increase the aggressiveness of testing until something breaks") and it
silently mis-handles several technical gaps that would corrupt the
deliverables fn-2 promises.

Without fn-3, fn-2's `just run` looks complete but produces evidence the
essay is robust whenever the truth is "the codebase isn't probing hard
enough." That's the opposite of the audit's purpose.

This epic addresses two clusters of gaps:

**Phase A — technical correctness (would corrupt fn-2's deliverables):**
1. Window-aware predicate retrofit + empirical-anchor drift check
2. Fiscal-to-calendar quarterly aggregation (enables `aggregate.us`/`.cn`)
3. Latest-fetched-wins read semantics + incremental ingest
4. BLS QCEW/OEWS wage-bill ingest + W(t) construction
5. HKEX manual-seed for Tencent + 6-K interim ifrs path + Chinese aggregate
6. Earnings-call framing extraction pipeline (separating observation from
   classification)

**Phase B — adversarial sharpness (the codebase's actual purpose):**
7. Aggressiveness ratchet — when a run scores 0/10 falsified, automatically
   tighten thresholds + add stricter probes; track audit-aggressiveness
   over time
8. Cross-domain consistency meta-tests + killshot register +
   claim-weighted Bayesian update
9. Prior-art feedback loop — discovered priors auto-incorporate into
   `prior_art.yaml`; delta-audit re-runs against new pairs
10. Author-defends critique pass + apparatus formal-adequacy probes
11. Concurrent-run lock + Plotly determinism + strict-mode taxonomy
12. Essay-drift detection + audit-aggressiveness meta-dashboard

## Why this epic exists separately from fn-2

fn-2's tasks all answer "make `just run` exercise everything declared."
fn-3's tasks all answer "make `just run` exercise things HARDER than
declared." Conflating them is what produced the gap in the first place.

A run of `just run` after fn-2 alone tells you the essay survives
predefined tests. A run of `just run` after fn-2 **and** fn-3 tells you
either the essay survives tests it would prefer to fail, or that the
codebase has discovered weaknesses the essay author would object to.

## Scope

In:
- All 23 numbered gaps from the fn-2 critical review.
- Cross-epic dependency: many fn-3 tasks depend on fn-2 tasks (declared
  in description text, not as flowctl deps since they're cross-epic).

Out (separate epic territory):
- Multi-essay support (codebase generalized to audit other texts).
- Real-time streaming ingest (vs. batch-on-cadence).
- Web-served public dashboard.

## Approach

1. **Phase A first**, then Phase B. Phase A makes the deliverables honest;
   Phase B makes them sharp.
2. **Phase A is unblocked by fn-2 status** — most Phase A tasks depend on
   fn-2.1/fn-2.2 (foundations) but can ship in parallel with fn-2.4–10.
3. **Phase B requires fn-2.10 (claims-posterior) and fn-2.11 (report v2)
   to land first** — Phase B reweights and feeds back into them.
4. **Adversarial-aggressiveness tracking is a first-class artifact.**
   New `artifacts/audit_aggressiveness.json` records, per quarter, the
   threshold tightness and probe count, so a year-over-year flat line is
   itself a finding.
5. **Killshot register is explicit.** Predictions named in the essay's
   coda as "single highest-leverage falsifiers" (P5 for energy
   realization, P3-precedes-P1 for cross-domain temporal ordering, P4
   inversion for asymmetry) get categorical weight in the claims posterior
   — flipping them flips the claim regardless of other evidence.

## Quick commands (smoke tests after this epic)

```bash
SEC_USER_AGENT="ccaudit you@example.com" just run
# Examine the new artifacts
cat artifacts/audit_aggressiveness.json | jq '.threshold_tightness'
cat artifacts/cross_domain_checks.json | jq '.killshot_status'
cat artifacts/anchor_drift.json | jq '.flagged'
cat artifacts/W_t_series.csv | head            # quarterly wage-bill series
cat artifacts/claims_posterior.md | head -40   # now uses weighted update

# A year-over-year ratchet check
just run-aggressiveness-ratchet                # tighten thresholds for next run

# Prior-art feedback loop in action
uv run ccaudit prior-art --feed-back           # fold discovered priors into config
```

## Risks / dependencies

- **W(t) construction is judgement-laden**: cognitive-worker wage income
  is not a published series. Defining "cognitive worker" as SOC 13+15
  and computing wage-bill = avg_wage × employment_count introduces
  modelling choices that are themselves adversarially testable. Budget
  for this; document the choices explicitly.
- **Aggressiveness ratchet risks runaway tightening**: need a ceiling
  (no threshold tighter than what the essay text itself states) and a
  human-in-loop check before applying tightened thresholds permanently.
- **Killshot weights are subjective**: based on essay's stated
  hierarchy. If reasonable readers disagree, the codebase should expose
  the weights in config so they can be perturbed.
- **Author-defends critique pass risks confirmation bias**: by simulating
  the essay author's defense, the LLM may produce a "best defense" that
  papers over real gaps. Run with explicit skeptic-prompted counter-pass
  alongside.
- **Prior-art feedback loop can balloon `prior_art.yaml`**: cap discovery
  per quarter; require minimum priority strength to incorporate.
- **Plotly determinism**: stripping timestamps may break the official
  Plotly versioning embed. Accept the trade.

## Acceptance

**Phase A — technical correctness:**
- [ ] All registered predicates honor `EvidenceBundle.window_*` fields.
      No predicate returns `truth=True` (falsified) from absence-of-event
      while window is open.
- [ ] `corporate_capex.aggregate.us` and `corporate_capex.aggregate.cn`
      series exist with calendar-quarter alignment across companies with
      different fiscal years (MSFT June, GOOGL Dec, BABA March).
- [ ] `read_series` returns latest-fetched-wins per record key (not the
      union of all runs).
- [ ] `labor.wage_bill.soc13`, `.soc15`, and `.cognitive_total` series
      exist back to ≥2010, quarterly, real (CPI-deflated).
- [ ] Tencent capex available via manual-seed + (where possible) 6-K
      ifrs-full path. P4 scoreable end-to-end.
- [ ] Earnings-call framing extraction is a separate two-stage pipeline:
      (a) ingest transcript → emit raw text record; (b) classify with
      structured rubric → emit framing record. Curator review queue
      visible in `data/seeds/earnings_calls/queue/`.
- [ ] Empirical anchors check (`ccaudit anchors verify`) flags drift
      >5% from essay-stated values for any of: Bain $800B/yr revenue
      gap; Pave Gen Z 6.8% software workforce share; Brynjolfsson-
      Chandar-Chen 22-25 cohort decline; Dominion 47 GW contracted;
      ERCOT >233 GW queue.

**Phase B — adversarial sharpness:**
- [ ] When a run scores 0/10 falsified, `ccaudit ratchet` proposes
      tightened thresholds for next run; proposals land in
      `artifacts/proposed_thresholds.yaml` requiring explicit operator
      apply (no auto-apply by default).
- [ ] `artifacts/audit_aggressiveness.json` records per-run: threshold
      tightness (vs. essay-stated baseline), probe count, predicate
      count, prior count.
- [ ] Cross-domain consistency meta-tests live in
      `src/ccaudit/predictions/meta.py` and check temporal-ordering
      relationships. Each invalidating pattern from the essay's coda is
      a registered meta-predicate.
- [ ] Killshot register: predictions essay-named as
      "highest-leverage" carry categorical weight in claims posterior.
      Failing P5 (energy realization >75% of contracted) flips the
      relevant claim posteriors regardless of other evidence.
- [ ] Claims-posterior update is hierarchical (not flat Beta-Binomial):
      contributing predictions can be weighted; killshots can flip; the
      mapping in `config/claims.yaml` carries the weights.
- [ ] Prior-art feedback loop: `prior_art_hunter` discoveries
      (priority_strength ≥ 0.7) auto-emit a candidate
      `config/prior_art.yaml.proposed.delta` for operator merge.
- [ ] New critique pass: `essay_author_defends` runs with the role
      "you are the essay author defending against this audit; identify
      the strongest observation that would cause you to abandon the
      thesis."
- [ ] Apparatus formal-adequacy probes: structured tests that
      Apparatus 1's Shannon-channel claim and Apparatus 2's
      predator-prey assignment are themselves applicable, not just
      well-parameterized. Output: `artifacts/formal_adequacy.md`.
- [ ] Concurrent-run lock under `artifacts/.lock`; Plotly outputs
      strip embedded timestamps so atlas HTML is byte-stable across
      identical inputs.
- [ ] `just run --strict` distinguishes:
      - `error` (network/parse failure) → exit 1
      - `skipped_no_creds` (declared keyed/paid, no env var) → exit 0
        with warning
      - `skipped_manual` (manual-tier seed missing) → exit 0 with
        warning unless `--strict-manual`.
- [ ] Essay-drift detection: `ccaudit essay diff` compares the live
      `docs/essay.md` against the snapshot used to derive
      `predictions.yaml`/`claims.yaml`. Substantial drift writes a
      flag to `artifacts/essay_drift.md`.
- [ ] Audit-aggressiveness meta-dashboard exposes year-over-year
      threshold tightening, new-probe count, claim-posterior shift in
      a single Plotly figure.

## References

- This conversation's critical review of fn-2 (the 23-gap enumeration)
  is the source of every task in this epic.
- Essay text passages that ground each Phase B task:
  - "If the codebase comes up clean, increase the aggressiveness of
    testing until something breaks." — prompt.md final-instruction
    (drives task fn-3.7).
  - "The single highest-leverage observation that would invalidate the
    cross-domain structure is energy-realization-rate stability."
    — essay.md cross-domain summary (drives task fn-3.8 killshot
    register).
  - "Inconsistencies that would invalidate the cross-domain structure:
    if pension Mag-7 trim (Prediction 3) precedes hyperscaler capex
    revision (Prediction 1) ..." — essay.md (drives task fn-3.8
    cross-domain meta-tests).
  - "Bayesian update on each of the six original claims given current
    evidence" — prompt.md (drives task fn-3.8 hierarchical update).
  - "The essay's empirical anchors are re-verified during ingestion.
    Substantial drift is flagged in the critique report." — prompt.md
    data-discipline (drives task fn-3.1 anchor check).

## Open questions

- **Aggressiveness ratchet ceiling**: should it cap at the essay's own
  stated thresholds, or is "stricter than the essay" a valid mode?
- **Killshot configurability**: hard-code essay-named killshots, or
  expose them all in `claims.yaml` for perturbation?
- **W(t) cognitive-worker definition**: SOC 13+15 only? Add SOC 17
  (architecture/engineering)? The choice is itself an
  adversarial-testing axis.
- **Author-defends pass model**: same `claude-opus-4-7` as other passes,
  or use a fresh model context to reduce within-conversation bias?
