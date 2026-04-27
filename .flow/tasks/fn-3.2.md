# fn-3.2 Fiscal-to-calendar quarterly aggregation (corporate_capex.aggregate.us/cn)

## Description
# fn-3.2 — Fiscal-to-calendar quarterly aggregation

Build the aggregator that produces `corporate_capex.aggregate.us` and
`corporate_capex.aggregate.cn` series from per-entity standalone-quarter
records, handling that companies have different fiscal-year-end dates.

## What

1. New module `src/ccaudit/data/aggregator.py` with pure functions:
   ```python
   def fiscal_to_calendar_quarter(period_end: date, fiscal_year_end: str) -> tuple[int, int]
       """Map a fiscal period end to (calendar_year, calendar_quarter)."""

   def aggregate_capex_by_calendar_quarter(
       records: list[CapexRecord],
       entities: list[EntityConfig],
       group_by: Literal["jurisdiction", "tag"],
   ) -> list[AggregateCapexRecord]:
       """Sum per-entity standalone-Q capex into per-(group, calendar-quarter) rows."""
   ```
2. New schema `AggregateCapexRecord` in `data/schema.py`:
   ```python
   class AggregateCapexRecord(_Record):
       group_id: str          # "us", "cn", "hyperscaler", etc.
       calendar_year: int
       calendar_quarter: int  # 1-4
       capex_total_usd: float
       contributing_entity_ids: list[str]
       contributing_entity_count: int
   ```
3. New CLI: `ccaudit aggregate run` after `ccaudit ingest --all`,
   producing `corporate_capex.aggregate.us` (group=us jurisdiction,
   tagged hyperscaler/big_four/ai_capex_tracked),
   `corporate_capex.aggregate.cn` (group=cn jurisdiction).
4. Wire the aggregate emission into `just run` between
   `ingest` and `score`.
5. Currency normalization: BABA capex reported in CNY → convert to
   USD via a stable conversion (initially: stub at fixed quarterly
   rate from `config/fx_rates.yaml`; follow-on epic could wire live FX).

## Edge cases

- MSFT's fiscal Q4 (Apr-Jun) is calendar Q2.
- BABA's fiscal Q1 (Apr-Jun) is calendar Q2 — same calendar quarter
  as MSFT FY-end. Aggregator must not double-count.
- Some entities lack a quarter (e.g., MSFT has no standalone calendar
  Q1 because fn-2.4 derives Q4 from 10-K). Aggregate honors NULL by
  rolling-forward the last known value with a quality flag.
## Acceptance
# Acceptance — fn-3.2

- [ ] `ccaudit aggregate run` writes `corporate_capex.aggregate.us`
      with one row per calendar quarter ≥ 2024.
- [ ] `corporate_capex.aggregate.cn` exists with BABA + Tencent (after
      fn-3.5) capex converted to USD.
- [ ] Calendar Q3 2025 sum across MSFT/GOOGL/META/AMZN matches the
      sum of standalone-Q values from EDGAR within 1%.
- [ ] Unit tests in `tests/data/test_aggregator.py` for:
      - June 30 fiscal-year-end → maps to calendar Q2
      - March 31 fiscal-year-end → maps to calendar Q1
      - Missing-quarter rollforward
- [ ] P4 (`P4_geopolitical_asymmetry_us_first`) becomes scoreable
      against the new aggregates.
- [ ] `uv run pytest -q` green.
## Done summary
# Done — fn-3.2

Fiscal-to-calendar quarterly aggregation with FX conversion. Produces corporate_capex.aggregate.<jurisdiction> series. CLI: ccaudit aggregate run.

## Files touched
- src/ccaudit/data/aggregator.py
- src/ccaudit/cli.py
- config/fx_rates.yaml
- tests/data/test_aggregator.py

## Tests
tests/data/test_aggregator.py 3 passed
## Evidence
- Commits:
- Tests:
- PRs: