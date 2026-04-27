# fn-3.10 Author-defends critique pass + apparatus formal-adequacy probes

## Description
# fn-3.10 — Author-defends critique pass + apparatus formal-adequacy probes

Two adversarial probes that don't fit the existing
hostile-domain-expert pattern.

## What

### A. Author-defends critique pass

New entry in `config/critique_passes.yaml`:

```yaml
- id: essay_author_defends
  role: |
    You are the essay's author defending the thesis against this audit.
    Your goal is identifying the SINGLE observation that, if observed,
    would convince YOU you were wrong. Not a list — one specific,
    measurable observation, with the lowest possible threshold for
    "would convince me."
  instruction: |
    Read the codebase's current scoring results AND the essay. State the
    single most damaging observation that has not yet been observed. If
    that observation IS in the codebase's prediction set, identify which
    prediction and what value would constitute it. If it is NOT yet in
    the codebase, propose a new prediction (with falsification condition
    in the same format as predictions.yaml).
  target_sections: [coda, section_2, section_3]
  model: claude-opus-4-7
  temperature: 0.2
```

Output is consumed by fn-2.11's report under a new "Author-defends"
section. Any newly-proposed prediction is held in
`artifacts/proposed_predictions.yaml` for operator review (similar
to ratchet propose-vs-apply pattern).

### B. Apparatus formal-adequacy probes

Stress sweeps test parameter sensitivity. Goodness-of-fit tests model
selection. Neither tests the meta-claim that the apprentice pipeline
IS a Shannon channel, or that AI-capital × wage-income IS a
predator-prey system.

Add structured probes in `src/ccaudit/apparatus/adequacy.py`:

```python
def channel_adequacy_probes(
    distribution: TaskDistribution,
    sub: SubstitutionVector,
) -> list[AdequacyFinding]:
    """Probe whether Shannon-channel framing is even applicable.

    Probes:
      1. Variance functional sensitivity: does the apparatus's verdict
         depend on which functional form (second_moment, entropy,
         weighted_range)? Apparatus should be functional-form-robust
         if the framing is correct.
      2. Bimodal-distribution failure: construct a bimodal task
         distribution where AI substitution INCREASES variance (we
         have a test for this); confirm the apparatus reports it as
         pathological vs. as a feature of the framing.
      3. Capacity vs. promotion-rate decoupling: in regimes where
         capacity bound is high but observed promotion is low, the
         framing is incomplete. Flag.
    """

def ecology_adequacy_probes(
    params: EcologyParams,
    w_t: pl.DataFrame,  # empirical W series (from fn-3.4)
    k_t: pl.DataFrame,  # empirical K series (aggregate.us, fn-3.2)
) -> list[AdequacyFinding]:
    """Probe whether predator-prey framing is even applicable.

    Probes:
      1. Time-scale separation: predator-prey requires K and W to
         vary on similar time scales. If K varies on years and W on
         decades, the framing is questionable. Flag if separation
         > 5x.
      2. Sign-of-coupling: empirical Granger-causality W→K and K→W;
         if both are weak, the predator-prey assignment is wrong.
      3. Type II response: if empirical fit prefers Type I (linear)
         response over Type II (saturating), the Rosenzweig
         specification doesn't bind.
    """
```

Output: `artifacts/formal_adequacy.md` integrated into the report.

## Reuse points

- Critique-pass infrastructure (existing).
- Adversarial helpers in `apparatus/channel.py` already include
  `adversarial_variance_increase`.
- W(t) from fn-3.4, K(t) aggregate from fn-3.2.
## Acceptance
# Acceptance — fn-3.10

- [ ] New critique pass `essay_author_defends` in
      `config/critique_passes.yaml`.
- [ ] When run with real LLM, the output identifies a specific
      observation that would falsify the thesis.
- [ ] Newly-proposed predictions land in
      `artifacts/proposed_predictions.yaml` (operator-review gated).
- [ ] `src/ccaudit/apparatus/adequacy.py` exists with channel +
      ecology adequacy probes.
- [ ] `ccaudit apparatus check-adequacy` CLI runs the probes and
      writes `artifacts/formal_adequacy.md`.
- [ ] Quarterly report has a "Formal adequacy" section.
- [ ] Quarterly report has an "Author-defends" section under
      adversarial passes.
- [ ] Tests in `tests/apparatus/test_adequacy.py`.
- [ ] `uv run pytest -q` green.
## Done summary
# Done — fn-3.10

Author-defends critique pass added to config; apparatus adequacy probes module + tests

## Files touched
- src/ccaudit/apparatus/adequacy.py
- config/critique_passes.yaml
- tests/apparatus/test_adequacy.py

## Tests
tests passed
## Evidence
- Commits:
- Tests:
- PRs: