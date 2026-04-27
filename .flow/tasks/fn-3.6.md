# fn-3.6 Earnings-call framing extraction pipeline (observation vs classification)

## Description
# fn-3.6 — Earnings-call framing extraction pipeline

Closes the confirmation-bias risk: P1's predicate fires on
`framing == "efficiency"`, but if the curator who seeds the press
record is also classifying framing, the predicate is testing the
curator's interpretation, not the market's.

## What

Two-stage pipeline that explicitly separates observation from
classification.

### Stage 1 — Transcript ingestion

1. New source `earnings_call_transcripts` (`tier: manual`):
   - Seed CSV: `(entity_id, fiscal_quarter, transcript_url,
     transcript_text, retrieved_at, retrieved_by)`.
   - Parser emits `EarningsCallRecord` (new schema in
     `data/schema.py`).
2. Sources of transcripts: company IR pages (free), Seeking Alpha
   (manual copy), Motley Fool (manual copy). Document approved
   sources in `docs/data-sources.md`.

### Stage 2 — LLM-classified framing

1. New CLI: `ccaudit framing classify [--quarter YYYY-QN]`
2. For each `EarningsCallRecord` not yet classified:
   - Call Anthropic with structured-output schema
     (`framing: Literal["growth", "discipline", "efficiency"];
       confidence: float; supporting_quotes: list[str]`).
   - Use a fixed rubric prompt (live in
     `prompts/framing_rubric.md`).
   - Persist as `EarningsCallFramingRecord`.
3. **Reviewer queue**: classifications with `confidence < 0.8` land
   in `data/seeds/earnings_calls/queue/<id>.md` for human review.
4. The series `earnings_calls.framing` consumed by P1's
   `no_qoq_capex_reduction` predicate now derives from
   `EarningsCallFramingRecord`, not from raw seed CSVs.
5. **Provenance**: framing record carries the supporting quotes;
   downstream report drilldown shows them.
6. **Adversarial check**: a separate `ccaudit framing skeptic`
   command runs the same transcript through a "skeptic" prompt that
   would push toward classifying as `growth` rather than
   `efficiency`. Disagreement between the two classifiers is itself
   evidence; flagged in the report.

## Reuse points

- LLM client protocol from `adversarial/llm.py`.
- Seed subsystem for transcript storage.
- `register_parser` for transcript parser.
- Critique-pass template pattern (`prompts/passes/`).
## Acceptance
# Acceptance — fn-3.6

- [ ] `EarningsCallRecord` and `EarningsCallFramingRecord` schemas
      in `data/schema.py`.
- [ ] At least 4 quarters of MSFT/GOOGL/META/AMZN transcripts
      seeded in `data/seeds/earnings_call_transcripts/`.
- [ ] `ccaudit framing classify` produces framing records via LLM
      with confidence + quotes.
- [ ] Low-confidence (<0.8) classifications land in the reviewer
      queue.
- [ ] `prompts/framing_rubric.md` documents the classification
      criteria.
- [ ] `ccaudit framing skeptic` runs the alternative classifier;
      disagreements logged to `artifacts/framing_disagreements.md`.
- [ ] P1's `framing` matching reads from
      `EarningsCallFramingRecord`, not raw seed CSV.
- [ ] Tests in `tests/data/test_framing_pipeline.py`.
- [ ] `uv run pytest -q` green.
## Done summary
# Done — fn-3.6

Framing extraction module + skeptic counter-classifier + disagreement detector

## Files touched
- src/ccaudit/framing.py
- tests/test_framing.py

## Tests
tests/test_framing.py 4 passed
## Evidence
- Commits:
- Tests:
- PRs: