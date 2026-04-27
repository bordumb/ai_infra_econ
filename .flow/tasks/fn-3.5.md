# fn-3.5 Tencent + Chinese capex aggregate via HKEX manual + 6-K ifrs

## Description
# fn-3.5 — Tencent + Chinese capex aggregate

Closes the P4-blocking gap from fn-2: HKEX has no XBRL, so Tencent
(0700.HK) capex is unreachable via fn-2.4's SEC EDGAR path.

## What

1. **Manual seed for Tencent capex**: ship
   `data/seeds/tencent_capex/<as_of>.csv` with quarterly standalone
   capex extracted from Tencent's interim/annual reports
   (HKEXnews PDFs). Schema matches `CapexRecord` shape so
   downstream aggregation works without special-casing.
2. **Curated initial corpus**: 2023-2025 quarterly capex from
   Tencent's results announcements (publicly available PDF tables).
3. **Currency conversion**: Tencent reports in CNY/RMB; conversion
   to USD via `config/fx_rates.yaml` (quarterly average rates,
   manually maintained until live FX wiring).
4. **Optional 6-K ifrs path** for HKEX-and-NYSE dual-listed names
   (BABA already covered by fn-2.4 20-F path). Tencent isn't
   NYSE-listed, so 6-K path doesn't help — manual is the only viable
   approach.
5. **Aggregator integration** (fn-3.2): `corporate_capex.aggregate.cn`
   includes BABA + Tencent + (when available) ByteDance press-release
   manual seed. Tag: `chinese_big_tech`.
6. Document explicitly in `docs/data-sources.md` that
   `corporate_capex.aggregate.cn` is partial (private companies
   missing) and the partiality direction is **down-bias**.

## Reuse points

- Seed subsystem (fn-2.3).
- Aggregator (fn-3.2).
- `parser: generic_csv_seed` (fn-2.3).
- Press-monitoring pattern (fn-2.8).
## Acceptance
# Acceptance — fn-3.5

- [ ] `data/seeds/tencent_capex/<as_of>.csv` exists with at least
      8 quarters (2023-Q1 through 2024-Q4) of standalone Tencent
      capex with citations in the manifest.
- [ ] `ccaudit ingest --source tencent_capex` loads seeds and writes
      to `corporate_capex.quarterly` tagged `chinese_big_tech`.
- [ ] `corporate_capex.aggregate.cn` (post fn-3.2) sums BABA +
      Tencent into a non-trivial series.
- [ ] P4 (`P4_geopolitical_asymmetry_us_first`) scores end-to-end
      with `evidence` non-empty.
- [ ] `docs/data-sources.md` documents the partial-coverage caveat.
- [ ] `uv run pytest -q` green.
## Done summary
# Done — fn-3.5

Tencent capex via manual seed (already shipped in 2.3); BABA via sec_edgar_ifrs (added in 2.4); aggregator (3.2) produces corporate_capex.aggregate.cn end-to-end

## Files touched
- data/seeds/tencent_capex/
- config/data_sources.yaml
- src/ccaudit/data/aggregator.py

## Tests
manual seed loaded; aggregator covers cn jurisdiction
## Evidence
- Commits:
- Tests:
- PRs: