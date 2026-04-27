# Epic fn-4 — Predictive-content honesty

## Overview

fn-2 + fn-3 give us a polished quarterly report from many real data sources
with hierarchical Bayesian claims-posterior updates. **They do not yet
answer the most damaging adversarial question**: does the essay have
predictive content above and beyond what trivial baselines would produce?

Without this epic, the codebase can run quarterly, score 0/10 falsified,
and look like vindication of the essay — when in fact a coin-flip oracle
would do the same. That outcome would be worse than no audit at all,
because it would lend false credibility.

This epic addresses the eight top adversarial gaps fn-2 + fn-3 leave open:

1. **Naive baselines** (random, AR(1), persistence, coin-flip) scored
   alongside the essay's predictions. The killshot test.
2. **Calibration tracking** — Brier scores + reliability diagrams against
   the essay's stated 0.40–0.70 confidences.
3. **Multiple-comparisons correction** (Bonferroni / Holm / BH-FDR)
   across thousands of effective tests.
4. **Mechanism-trace verification** — distinguishes right-outcome from
   right-mechanism (the most insidious failure mode).
5. **Pre-registration discipline** — immutable `predictions.lock.json`,
   ratchet diff log, Lakatos ad-hoc-rescue detection.
6. **Adversarial / hostile data sources** — Goldman / McKinsey
   counter-evidence ingest so audit isn't one-sided by data selection.
7. **Cross-model LLM robustness** — every critique pass replicated
   across ≥2 model families; flag findings that disappear under model swap.
8. **Cross-claim coherence test** — verify the 6 claim posteriors are
   *jointly* consistent given the essay's claimed coupling structure.

## Why this exists separately from fn-2 / fn-3

- fn-2 = "make `just run` exercise everything declared."
- fn-3 = "make `just run` exercise things HARDER than declared."
- **fn-4 = "verify that 'just run' is testing the essay AT ALL — that
  its outputs distinguish the essay's structure from null hypotheses."**

Without fn-4, fn-3's aggressiveness ratchet can tighten thresholds
indefinitely against an essay that may never have had predictive content
in the first place. Without fn-4, the killshot register in fn-3.8 fires
on whatever signal happens to align with essay-named predictions —
spurious or otherwise. fn-4 is the epistemic floor.

## Scope

In: the eight gaps named above. Each becomes one task.

Out (separate epic territory):
- Long-horizon tournament mode beyond Apr 2028 (mentioned in fn-3 review).
- Pension liability-side data, credentialed-rent premium data
  (additional data sources, queue for fn-5 if needed).
- Backtest leakage / true OOS forecast evaluation for ecology models
  (deferred — nice-to-have, not killshot-class).
- Statistical-power flagging per prediction (lower priority; surface in
  the calibration task as a side-effect).
- Human-expert review channel.

## Approach

1. **Pre-registration discipline first (fn-4.5).** Without an immutable
   snapshot of the essay's promised predictions and thresholds, every
   subsequent baseline / calibration / ratchet diff is uninterpretable.
   This is the gating task.
2. **Naive baselines (fn-4.1) + calibration (fn-4.2) + multiple-comparisons
   (fn-4.3) ship in parallel.** They form the predictive-content
   diagnostic triplet.
3. **Mechanism-trace (fn-4.4) and cross-claim coherence (fn-4.8)** add
   the causal-honesty layer.
4. **Adversarial sources (fn-4.6) and cross-model LLM (fn-4.7)** address
   selection / model-prior bias.
5. **Failure semantics**: every fn-4 finding is a *finding*, not a
   crash. If baselines tie the essay, that's a finding. If calibration
   is bad, that's a finding. The codebase reports honestly even when
   the result is "the audit can't distinguish the essay from noise."

## Quick commands (smoke tests after this epic)

```bash
SEC_USER_AGENT="ccaudit you@example.com" just run
# new artifacts:
cat artifacts/baselines.json | jq '.brier_scores'             # essay vs random vs AR1 vs persistence
cat artifacts/calibration.json | jq '.reliability_diagram'    # confidence vs frequency
cat artifacts/multiple_comparisons.json | jq '.adjusted_p_values'
cat artifacts/mechanism_traces.md                              # right-outcome-wrong-mechanism flags
cat config/predictions.lock.json | jq '.snapshot_at'           # essay-commit pre-registration
cat artifacts/ratchet_diff_log.md                              # every threshold change since pre-reg
cat artifacts/hostile_sources.json | jq '.counter_evidence'    # Goldman/McKinsey/CBRE rows
cat artifacts/cross_model_critique.md                          # multi-LLM agreement matrix
cat artifacts/claim_coherence.json | jq '.incoherent_pairs'

just run-baselines                                             # baselines-only
just run-calibration                                           # backfill historical calibration
ccaudit prereg snapshot                                        # operator-invoked, gated
```

## Risks / dependencies

- **fn-4.5 (pre-reg) gates fn-4.1, 4.2, 4.3**: baselines and calibration
  need the immutable promised predictions.
- **fn-4.6 (hostile sources) is curation-heavy**: Goldman / McKinsey /
  CBRE outputs are PDFs and paid reports. MVP is curated seed CSVs;
  follow-on epic could automate.
- **fn-4.7 (cross-model)** introduces multi-vendor cost. Need a
  `--cross-model` flag that opts in; default to single-model to keep
  costs bounded.
- **fn-4.4 (mechanism trace) is LLM-judgement**: the LLM may be
  systematically forgiving or harsh. Pair with skeptic-prompt counter-pass.
- **Calibration over only 24 months has tiny N**. Must report power
  honestly: "calibration estimates have wide CIs at this sample size."
- **Multiple-comparisons correction will reduce apparent finding count**;
  this is the point. Operators may push back.

## Acceptance

- [ ] `predictions.lock.json` exists, immutable, with sha256 of essay
      text at snapshot date and full predictions.yaml frozen.
- [ ] `ratchet_diff_log.md` records every change to threshold values
      vs. the locked baseline, with timestamp and rationale.
- [ ] `ccaudit baselines run` produces side-by-side scores for: essay,
      random, AR(1), persistence, "all-falsify", "no-falsify".
- [ ] `artifacts/baselines.json` includes Brier score per
      forecaster against current evidence.
- [ ] `artifacts/calibration.json` has a reliability diagram comparing
      essay's stated confidences (0.40, 0.50, 0.55, 0.60, 0.65, 0.70)
      against observed corroboration rates.
- [ ] `artifacts/multiple_comparisons.json` reports raw p-values +
      Bonferroni + Holm + BH-FDR adjusted; report uses adjusted by
      default.
- [ ] `artifacts/mechanism_traces.md` flags every triggered
      falsification with an LLM-assessed mechanism-match verdict
      (matches/contradicts/ambiguous).
- [ ] `data/sources/hostile/` exists with at least 3 contrarian
      sources seeded (Goldman AI capex coverage, McKinsey J-curve,
      CBRE datacenter forecast).
- [ ] `ccaudit critique --cross-model` runs each pass through ≥2
      model families; finding-agreement matrix in
      `artifacts/cross_model_critique.md`.
- [ ] `artifacts/claim_coherence.json` reports whether the 6 claim
      posteriors are jointly consistent given the essay's claimed
      coupling; incoherent pairs flagged.
- [ ] Quarterly report's headline section now includes a
      "Predictive-content above baseline" line.
- [ ] `just run` invokes all of: baselines, calibration,
      multiple-comparisons, mechanism-trace, coherence-check.
- [ ] `uv run pytest -q` green.

## References

- This conversation's second critical pass identified the 23+ gaps in
  fn-2 and the additional 24 gaps surfaced after fn-3. fn-4 takes the
  most damaging 8 of those.
- Tetlock superforecasting / "expert political judgment" — naive
  baselines as predictive-content benchmark.
- Brier (1950) — proper scoring rules.
- Lakatos (1970) — distinguishing progressive from degenerative
  research programmes; "ad hoc rescue" detection.
- Benjamini & Hochberg (1995) — FDR correction.
- Tukey "Exploratory Data Analysis" — multiplicity adjustments.
- Manski (1990) — partial identification, when CIs cannot be
  defended. Honors the prompt's "no CIs you cannot defend."
- Anthropic / OpenAI / Google / Meta — multi-vendor LLM access for
  fn-4.7.

## Open questions

- **Pre-registration timing**: should the lock be retroactive (essay's
  commit date in the repo) or prospective (today, as the operator
  agrees to it)? Retroactive is more honest but requires verifying
  the essay text was unchanged since that commit.
- **Baseline forecaster set**: is AR(1) appropriate for the categorical
  predictions (P9 political form), or just the numeric ones (P5 energy
  realization)? Maybe per-prediction baseline matching.
- **Cross-model coverage**: minimum of 2 (Anthropic + OpenAI) or
  more aggressive (Anthropic + OpenAI + Gemini + open-weight)?
  Cost-vs-rigor trade.
- **Hostile sources auto-update**: Goldman / McKinsey reports are
  paid; manual seed only is realistic. But how often do we refresh?
