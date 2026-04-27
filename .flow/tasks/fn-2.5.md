# fn-2.5 Free sources batch A: IMF CDIS + NY Fed labor

## Description
# fn-2.5 — Free sources batch A: IMF CDIS + NY Fed labor

## What

1. **IMF CDIS** (`imf_cdis_fdi`):
   - Endpoint: `https://sdmxcentral.imf.org/ws/public/sdmxapi/rest/data/CDIS/{key}?format=jsondata&startPeriod=2018&endPeriod=2028`
   - Per-jurisdiction fetch via the new `target_kind: jurisdiction`
     enumerator (fn-2.2).
   - Real parser `parse_imf_cdis` walks SDMX-JSON `dataSets[0].series`,
     emits one `FDIFlow` record per (jurisdiction, period).
   - Series produced: `capital_flows.fdi`.
2. **NY Fed College Labor Market** (`ny_fed_labor`):
   - Endpoint: `https://www.newyorkfed.org/medialibrary/Research/Interactives/Data/college-labor-market/College-labor-data`
   - Returns JSON (despite no extension). Parser extracts the
     `underemployment` series + the `cohort_employment` breakdowns.
   - Series produced: `labor.recent_grad_underemployment`,
     `labor.entry_cohort_employment`, `labor.senior_cohort_employment`.
   - Replace the misuse of `GridRealizedLoad` schema in the current stub
     with proper `LabourSnapshot` schema (add to `data/schema.py`).

## Reuse points

- `enumerate_targets` jurisdiction enumerator from fn-2.2.
- `_Record` provenance base; `register_parser` decorator.

## Tests

- respx-mocked SDMX-JSON sample for IMF (one full real-shaped fixture).
- respx-mocked NY Fed JSON sample (one full real-shaped fixture).
- Predicate `series_below_threshold` should now return real-data verdicts
  for P2 against the loaded NY Fed series (test that the scorer flow
  works end-to-end with these series).
## Acceptance
# Acceptance — fn-2.5

- [ ] `ccaudit ingest --source imf_cdis_fdi` writes ≥ 1 row per
      jurisdiction in `jurisdictions.yaml`.
- [ ] `ccaudit ingest --source ny_fed_labor` writes
      `labor.recent_grad_underemployment` series with quarterly cadence.
- [ ] P2 (`P2_entry_cohort_underemployment`) now scores against real
      data — `robustness` is `robust` or `fragile` (not `unscoreable`).
- [ ] P8 (`P8_periphery_capital_reversal`) now scores; falsified=false
      expected as of today's date.
- [ ] respx fixtures checked into `tests/fixtures/imf_cdis_sample.json`
      and `tests/fixtures/ny_fed_labor_sample.json`.
- [ ] `uv run pytest -q` green.
## Done summary
# Done — fn-2.5

IMF CDIS SDMX-JSON parser + NY Fed labor JSON parser

## Files touched
- src/ccaudit/data/parsers.py

## Tests
88 passed
## Evidence
- Commits:
- Tests:
- PRs: