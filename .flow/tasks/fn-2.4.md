# fn-2.4 SEC EDGAR completion: Q4 derivation + 20-F ifrs-full path

## Description
# fn-2.4 — SEC EDGAR completion: Q4 derivation + 20-F ifrs-full

Two known gaps in the live SEC source.

## What

1. **Q4 derivation from 10-K**: when the parser builds the standalone-Q
   sequence for a fiscal year and the only fact for Q4 is the FY 10-K
   value (period_days ~365), derive standalone Q4 = FY − (Q1+Q2+Q3
   standalone). The current code already routes 10-K facts to the `annual`
   bucket — extend so a Q4 entry is synthesized into the `quarterly` map
   when (a) all three preceding standalone Qs exist for that
   fiscal year, (b) Q4 is missing, (c) a matching 10-K annual fact exists.
   Mark `_derived_from_annual: True` for provenance.
2. **20-F ifrs-full path** for foreign private issuers (BABA, Tencent
   primary listing under HK uses HKEX — different epic; here we wire BABA
   via its SEC 20-F):
   - Add a second source entry `sec_edgar_ifrs` with
     `entity_url_template: "https://data.sec.gov/api/xbrl/companyconcept/CIK{cik}/ifrs-full/{concept}.json"`
   - `concepts: [PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities]`
   - `regime: sec_foreign_private_issuer` (already on `baba` in entities.yaml)
   - Reuse the existing parser; add a `taxonomy` field to `parser_spec`
     and emit currency = entity's reporting currency (CNY for BABA).
3. Add CIKs for BABA (0001577552) and any other matching FPI we declare.

## Reuse points

- `parse_sec_edgar_capex` already handles YTD-derivation via `start`-grouping;
  Q4-from-10-K is the same pattern with the FY fact playing the role of
  YTD-9M.
- Per-entity enumeration already supports the IFRS path via
  `entity_url_template`; only the URL pattern + concept name change.

## Edge cases

- BABA fiscal year ends March 31 (already in entities.yaml). Confirm the
  start-date grouping handles non-calendar fiscal years correctly under
  the new ifrs-full path.
- Some 20-F filers report annual only (no quarterly XBRL). Mark such
  rows period_kind="fiscal_year" and don't synthesize fake quarters.
## Acceptance
# Acceptance — fn-2.4

- [ ] After `ccaudit ingest --source sec_edgar`, Microsoft has standalone
      Q4 (calendar Q2) values in `corporate_capex.quarterly` derived
      from the 10-K, with `_derived_from_annual: true` provenance.
- [ ] Same for any other big-four entity that lacks a standalone Q4 fact.
- [ ] New source `sec_edgar_ifrs` ingests BABA capex; rows show up under
      `corporate_capex.quarterly` tagged `chinese_big_tech`.
- [ ] Unit tests added in `tests/data/test_sec_edgar_parser.py` for:
      - Q4-from-FY derivation when standalone Q4 absent
      - Q4-from-FY skipped when standalone Q4 present
      - ifrs-full payload shape parsed correctly
- [ ] No regression on the existing 12 EDGAR-related tests.
- [ ] `uv run pytest -q` green.
## Done summary
# Done — fn-2.4

SEC EDGAR Q4-from-10K derivation; sec_edgar_ifrs source for BABA 20-F (CIK added)

## Files touched
- src/ccaudit/data/parsers.py
- config/entities.yaml
- config/data_sources.yaml
- tests/data/test_sec_edgar_parser.py

## Tests
tests/data/test_sec_edgar_parser.py 6 passed; full suite 88 passed
## Evidence
- Commits:
- Tests:
- PRs: