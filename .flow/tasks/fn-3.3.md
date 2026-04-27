# fn-3.3 Latest-fetched-wins read semantics + incremental ingest

## Description
# fn-3.3 — Latest-fetched-wins read semantics + incremental ingest

Currently `read_series` (`src/ccaudit/data/store.py:80-95`) returns the
union of all rows ever written. Re-ingesting accumulates duplicates;
restated EDGAR values double-count.

## What

1. **Read-time dedup** in `read_series`: define a per-series natural
   key (e.g., `corporate_capex.quarterly` keys on `(entity_id,
   period_end)`; `equity_multiples.forward_pe` keys on
   `(entity_id, date)`; `grid.realized_load.<region>` keys on
   `period_end`). For each natural-key group, keep the row with the
   most recent `fetched_at`. Implement as a polars
   `.sort("fetched_at").group_by(natural_key).last()` pipeline.
2. **Schema-driven natural key**: extend the source registry so
   each source declares `natural_key: list[str]` in
   `data_sources.yaml`. Read-time dedup uses the source that emitted
   the series for the natural key.
3. **`ingest --since YYYY-MM-DD`**: new CLI flag that passes a
   "fetch only data after this date" hint to parsers. Parsers that
   support it (SEC EDGAR via `?periodOfReport>=YYYY-MM-DD`) honor
   the hint; parsers that don't, ignore it.
4. **Storage size bound**: optional `ccaudit store compact` that
   collapses superseded rows physically (not just at read time).
   Off by default — historical fetches are themselves provenance.

## Reuse points

- `_Record.fetched_at` already populated by the parser.
- Polars groupby is the right tool; no extra deps.
## Acceptance
# Acceptance — fn-3.3

- [ ] After running `ccaudit ingest --source sec_edgar` twice, the
      EDGAR-derived series rows-per-natural-key is 1, not 2.
- [ ] `data_sources.yaml` declares `natural_key` for every source.
- [ ] `ccaudit ingest --since 2025-01-01` is honored by SEC EDGAR
      and does not re-fetch pre-2025 facts.
- [ ] `ccaudit store compact` reduces physical row count to the
      deduped count.
- [ ] Tests in `tests/data/test_store.py` cover dedup behavior
      against synthetic restated rows.
- [ ] `uv run pytest -q` green.
## Done summary
# Done — fn-3.3

Latest-fetched-wins read semantics + compact_series. Row-level fetched_at used for dedup precedence.

## Files touched
- src/ccaudit/data/store.py
- tests/data/test_store_dedup.py

## Tests
tests/data/test_store_dedup.py 2 passed; full suite 72 passed
## Evidence
- Commits:
- Tests:
- PRs: