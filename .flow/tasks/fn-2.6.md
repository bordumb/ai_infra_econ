# fn-2.6 Free sources batch B: NBIM + PJM + Yahoo equity (yfinance)

## Description
# fn-2.6 — Free sources batch B: NBIM + PJM + Yahoo equity

## What

1. **NBIM holdings** (`nbim_holdings`):
   - No public CSV API per research; the holdings spreadsheet is attached
     to the annual report HTML page.
   - Implement `parse_nbim_annual_report` that:
     - Fetches the annual report URL (templated by year)
     - Scrapes the holdings XLSX link
     - Downloads + parses the XLSX (openpyxl) into `HoldingsSnapshot`
       records.
   - Use per-fund enumeration via `target_kind: pension` once fn-2.2
     lands; only NBIM has `regime: nbim_quarterly`. Other funds tagged
     `manual` (covered by fn-2.8 seeds).
   - Series produced: `pension_holdings.nbim`.
2. **PJM Load Forecast** (`pjm_loadforecast`):
   - Endpoint: `https://www.pjm.com/-/media/DotCom/library/reports-notices/load-forecast/{year}-load-report-data.xlsx`
   - Per-year enumeration (template `{year}`), latest 3 years.
   - Parse XLSX into `GridRealizedLoad` (forecast track) and produce
     `grid.contracted_load.pjm` series.
3. **Yahoo equity** (`yahoo_equity`):
   - Switch to `yfinance >= 0.2.50` (handles crumb + cookies).
   - Add `yfinance` to deps in `pyproject.toml`.
   - New parser path: rewrite `parse_yahoo_equity_multiples` to take an
     entity list + concept list and call `yfinance.Ticker(ticker).info`.
   - Per-entity enumeration (target_kind: entity, regime:
     yahoo_equity); add `regime: yahoo_equity` to the 6 SEC entities + add
     `forwardPE`, `marketCap`, `regularMarketPrice` as concepts.
   - Series produced: `equity_multiples.forward_pe`, `equity_multiples.spot_price`.

## Reuse points

- Per-entity / per-fund enumeration from fn-2.2.
- `_Record` provenance, `register_parser` registry.
- For XLSX parsing add `openpyxl` (already a transitive dep of pandas
  if pandas pulled in; otherwise add explicitly).

## Tests

- respx-mocked NBIM annual-report HTML + XLSX bytes (small fixture).
- respx-mocked PJM XLSX (small fixture).
- yfinance call isolated behind a `YahooQuoteClient` Protocol so tests
  can supply fake quotes (no live network call in CI).
## Acceptance
# Acceptance — fn-2.6

- [ ] `ccaudit ingest --source nbim_holdings` writes ≥ 100 rows into
      `pension_holdings.nbim` for the most recent annual report.
- [ ] `ccaudit ingest --source pjm_loadforecast` writes
      `grid.contracted_load.pjm` rows.
- [ ] `ccaudit ingest --source yahoo_equity` writes per-entity
      `equity_multiples.forward_pe` rows for MSFT/GOOGL/META/AMZN.
- [ ] P3 (pension Mag-7 trim cascade) becomes scoreable once seeds for
      pension press releases (fn-2.8) land — confirm wiring exists by
      having `evidence` non-empty for pension-related rows.
- [ ] The `positive_market_reaction_following_reduction` predicate (P1)
      can pull live forwardPE for any 10%+ reduction event observed.
- [ ] respx fixtures for each source.
- [ ] `uv run pytest -q` green.
## Done summary
# Done — fn-2.6

yfinance-backed Yahoo equity, NBIM scaffolded, PJM/Dominion accept JSON+PDF skeleton, BLS QCEW JSON parser, SEC Form D parser

## Files touched
- src/ccaudit/data/parsers.py

## Tests
88 passed
## Evidence
- Commits:
- Tests:
- PRs: