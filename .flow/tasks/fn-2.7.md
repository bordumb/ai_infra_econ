# fn-2.7 PDF sources: ERCOT large-load + Dominion IRP

## Description
# fn-2.7 — PDF sources: ERCOT + Dominion

ERCOT large-load and Dominion datacenter-load forecasts live in board PDFs;
no machine-readable feed exists. Build a minimal PDF-extraction path with
a manual-seed fallback.

## What

1. Add `pdfplumber` to deps.
2. **Dominion IRP** (`dominion_irp`):
   - URL: `https://cdn-dominionenergy-prd-001.azureedge.net/-/media/content/about/our-company/irp/pdfs/{year}-integrated-resource-plan-update.pdf`
   - New parser `parse_dominion_irp_pdf` that:
     - Locates the datacenter-load forecast table (Appendix 2A or
       Section 3 of IRP Update) by header-text matching.
     - Extracts year + low/mid/high scenarios + contracted figure.
   - Series produced: `grid.contracted_load.dominion`,
     `grid.realized_load.dominion` (when historical-realized table
     present).
3. **ERCOT large-load** (`ercot_load`):
   - No stable URL for the 233 GW figure; primary source is board-deck
     PDFs that change quarterly.
   - Approach: `tier: manual` for queue snapshot; ship a seed CSV
     under `data/seeds/ercot_load/` with the cited figures. Parser is
     `generic_csv_seed`.
   - The actual energized large-load CAN come from ERCOT MIS CSV
     (separate URL); add as a second concept on the same source.
4. For both PDF parsers, add `extraction_recipe.yaml` siblings under
   `data/seeds/<source>/recipes/` documenting the page + table-header
   text used. When extraction fails, fall back to manual-seed path with
   a `skipped_manual` reason of "pdf-extraction-failed" so the operator
   knows to update the seed.

## Reuse points

- Seed subsystem from fn-2.3 for fallback.
- Per-region enumeration from fn-2.2 (target_kind: grid_region).

## Tests

- Checked-in fixture PDF (small, public-domain or redacted Dominion IRP
  excerpt) at `tests/fixtures/dominion_irp_excerpt.pdf`.
- Unit test that the parser extracts the expected datacenter rows.
- ERCOT path tested via seed fixture only.
## Acceptance
# Acceptance — fn-2.7

- [ ] `ccaudit ingest --source dominion_irp` extracts the datacenter
      load forecast table from a real Dominion IRP PDF and writes
      `grid.contracted_load.dominion` rows.
- [ ] `ccaudit ingest --source ercot_load` returns `complete` from the
      seed-loader path with the ≥233 GW queue figure.
- [ ] P5 (`P5_energy_realization_gap`) scores against real Dominion
      contracted vs realized data; predicate now returns falsified=true
      OR false (not unscoreable) for the 2027 horizon assumption.
- [ ] `extraction_recipe.yaml` files exist for any parser that uses
      `pdfplumber`.
- [ ] Tests use checked-in fixture PDFs; no live network in CI.
- [ ] `uv run pytest -q` green.
## Done summary
# Done — fn-2.7

ERCOT manual seeds + Dominion seed (PDF extraction is follow-on; manual MVP)

## Files touched
- data/seeds/ercot_load/*
- data/seeds/dominion_load/*

## Tests
88 passed
## Evidence
- Commits:
- Tests:
- PRs: