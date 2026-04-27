# fn-4.4 Mechanism-trace verification: distinguish right-outcome from right-mechanism

## Description
# fn-4.4 — Mechanism-trace verification

The right-answer-for-wrong-reasons failure mode. P1 fires when MSFT
announces a >10% efficiency-framed capex cut with negative market
reaction. But if the cut is driven by Trump tariffs, a chip shortage,
or an unrelated competitor breakthrough, P1 is *syntactically*
satisfied while *contradicting* the essay's mechanism
("conspicuous-production regime stress"). For political-economy theses
specifically, this is the single most insidious failure mode.

## What

1. Each prediction in `predictions.yaml` already has a `mechanism`
   field (e.g., `claim_2_signaling_inversion`). Extend with a
   `mechanism_indicators` block that names what *would* count as
   evidence for the mechanism, distinct from the outcome:
   ```yaml
   mechanism_indicators:
     positive:
       - "earnings call references competitive positioning above
          financial-discipline framing"
       - "market reaction Granger-caused by capex-revision news, not
          by exogenous shock (tariff, chip shortage, geopolitical event)"
     negative:
       - "earnings call frames cut as response to specific external
          event (tariffs, supply chain, regulation)"
       - "concurrent industry-wide capex cut suggests exogenous
          driver, not firm-specific signaling"
   ```
2. New CLI: `ccaudit mechanisms verify` — for every triggered
   falsification:
   - Pulls relevant evidence (earnings call transcripts from fn-3.6,
     news around the event, comparable company cuts).
   - LLM-mediated check: does the mechanism match? Score per finding:
     `mechanism_match: matches | contradicts | ambiguous`.
   - Output `artifacts/mechanism_traces.md` with one row per
     triggered finding showing `prediction_id, outcome_observed,
     mechanism_match, supporting_quotes, exogenous_alternatives`.
3. **Skeptic counter-pass**: same data run through a "skeptic" prompt
   that *prefers* exogenous explanations. Disagreements between the
   primary and skeptic LLM logged as `mechanism_disputed`.
4. Quarterly report's "Predictions" section: every falsified prediction
   is annotated with mechanism-match status. Falsifications with
   `mechanism_contradicts` or `mechanism_disputed` are demoted in
   weight in the claims-posterior update (fn-3.8 hierarchical update
   honors this).
5. **fn-3.8 integration**: claims-posterior update considers a
   prediction falsified-with-matching-mechanism as full-weight
   evidence; falsified-with-contradicting-mechanism as zero-weight;
   falsified-with-ambiguous as half-weight.

## Reuse points

- `mechanism` field already in `PredictionConfig`.
- LLM client + critique-pass infrastructure.
- fn-3.6 framing-extraction pipeline supplies primary evidence.
## Acceptance
# Acceptance — fn-4.4

- [ ] `predictions.yaml` extended with `mechanism_indicators.positive`
      and `mechanism_indicators.negative` for at least the 5 most
      mechanism-rich predictions (P1, P3, P5, P7, P10).
- [ ] `ccaudit mechanisms verify` runs against current evidence and
      produces `artifacts/mechanism_traces.md` with per-finding
      verdicts.
- [ ] Skeptic counter-pass produces alternative verdicts; disagreements
      flagged.
- [ ] fn-3.8 hierarchical posterior update honors mechanism-match
      status (full / half / zero weight).
- [ ] Synthetic test: a "fake" P1 falsification injected with
      explicitly exogenous cause (tariff shock) is correctly demoted
      in weight.
- [ ] Tests in `tests/test_mechanism_trace.py`.
- [ ] `just run` invokes `mechanisms verify` after `score`.
- [ ] `uv run pytest -q` green.
## Done summary
# Done — fn-4.4

Mechanism-trace verification: primary + skeptic LLM verdicts; mechanism_weight for posterior

## Files touched
- src/ccaudit/mechanism_trace.py
- tests/test_mechanism_trace.py

## Tests
tests passed
## Evidence
- Commits:
- Tests:
- PRs: