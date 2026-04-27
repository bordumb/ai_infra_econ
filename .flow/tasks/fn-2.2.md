# fn-2.2 Generic per-target enumeration (pension/grid/jurisdiction regimes)

## Description
# fn-2.2 — Generic per-target enumeration

`enumerate_targets` in `src/ccaudit/data/ingest.py:66-105` only branches on
`regime: sec_edgar` (matching entities in `entities.yaml`). Generalize so
the same mechanism works for pension funds, grid regions, and jurisdictions.

## What

1. Refactor `enumerate_targets(source, config)` to dispatch on `source.regime`
   over a registry of enumerators:
   - `entity` (existing) — iterate `config.entities` matching
     `entity.reporting.regime == source.regime`.
   - `pension` — iterate `config.pension_funds` matching
     `fund.reporting.regime == source.regime`.
   - `grid_region` — iterate `config.grid_regions` (no regime field on
     `GridRegionConfig` today; add an optional `regime` field).
   - `jurisdiction` — iterate `config.jurisdictions`.
2. Define an `Enumerator` protocol or a simple dispatch table:
   ```python
   ENUMERATORS: dict[str, Callable[[SourceConfig, AppConfig], list[FetchTarget]]]
   ```
3. Expand placeholder set in `entity_url_template` to:
   `{cik}`, `{ticker}`, `{entity_id}`, `{concept}` (existing) +
   `{fund_id}`, `{region_id}`, `{jurisdiction_id}`, `{year}`, `{quarter}`.
4. Add `target_kind` field to `SourceConfig` (default `entity`), so a single
   source declares which enumerator to use. SEC EDGAR keeps `target_kind:
   entity` (or omit; default).
5. Update `entities.yaml`, `pension_funds.yaml`, `grid_regions.yaml`,
   `jurisdictions.yaml` to add a `regime` field on each row that downstream
   per-source code will key off (e.g., `regime: nbim_quarterly` on NBIM,
   `regime: pjm_load_forecast` on PJM, `regime: imf_cdis` on jurisdictions).

## Reuse points

- Existing `enumerate_targets` SEC path is the template — preserve its
  behavior verbatim under `target_kind: entity`.
- `_resolve_headers` (ingest.py:108-129) stays unchanged.
## Acceptance
# Acceptance — fn-2.2

- [ ] `enumerate_targets` dispatches by `source.target_kind` over an
      enumerator registry.
- [ ] SEC EDGAR target enumeration is unchanged (regression test passes).
- [ ] A pension-tier source with `target_kind: pension` and a template
      using `{fund_id}` enumerates one target per matching fund.
- [ ] Same for grid_region (PJM, ERCOT, Dominion, MISO) and jurisdiction
      (IMF CDIS over the 8 jurisdictions).
- [ ] `tests/data/test_ingest_targets.py` extended with one per
      enumerator kind.
- [ ] No regressions in existing tests; full `uv run pytest -q` green.
## Done summary
# Done — fn-2.2

Generic per-target enumeration: dispatch on target_kind over entity/pension/grid_region/jurisdiction/credentialing_body

## Files touched
- src/ccaudit/data/ingest.py
- tests/data/test_ingest_targets.py

## Tests
tests/data/ 18 passed
## Evidence
- Commits:
- Tests:
- PRs: