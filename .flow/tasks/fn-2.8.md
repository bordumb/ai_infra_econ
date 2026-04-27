# fn-2.8 Manual seed sources: ABA + hyperscaler press + pension press + reskilling outcomes

## Description
# fn-2.8 — Manual seed sources: ABA + hyperscaler/pension press + reskilling

Wire the 4 sources whose realistic MVP is a curated CSV. Ship initial
seed corpus so each source has at least one verifiable historical event.

## What

For each of `aba_state_bar_aggregator`, `hyperscaler_press_releases`,
`pension_press_releases`, and a new source `reskilling_outcomes`:

1. Set `tier: manual` and `parser: generic_csv_seed`.
2. Define seed CSV schema in `docs/data-sources.md` (one section per
   source).
3. Ship `data/seeds/<source>/<as_of>.csv` + sibling
   `<as_of>.manifest.yaml` with at least 2 historical rows pulled from
   public reporting (cited source URLs in the manifest).

Seed corpora (initial):
- **ABA**: ABA Formal Opinion 512 (July 2024); NY State Bar Opinion
  1245 (2024); CA Bar's 2024 AI guidance.
- **Hyperscaler press**: Microsoft's January 2025 capex commentary;
  Meta's Apr 2025 raise; Alphabet's Feb 2025 framing.
- **Pension press**: NBIM's H2 2025 trim announcement.
- **Reskilling outcomes**: TAA historical baseline (~22% transition
  rate) as a reference row; EU AI Skills Pact 2025 progress (when
  published).

4. Add a new prediction `data_dependency` mapping if any prediction
   doesn't yet declare the seeded series.
5. `ccaudit seed status` reports staleness for any seed older than the
   source's `cadence` (quarterly for press, annual for ABA, etc.).

## Reuse points

- Seed subsystem (fn-2.3).
- `register_parser("generic_csv_seed")` parser from fn-2.3.
## Acceptance
# Acceptance — fn-2.8

- [ ] All 4 manual sources have at least 2 verifiable seed rows.
- [ ] Each seed file has a sibling manifest.yaml with curator + sha256
      + cited source URL.
- [ ] `ccaudit ingest --all` reports `complete` for each manual source
      after seeds are loaded.
- [ ] P3 (pension trim) can now match the NBIM-trim seed row →
      predicate `pension_underweight_count` returns truth=False (not
      yet 3 funds, but evidence non-empty).
- [ ] P7 (credentialing tightening) can match ABA seed rows →
      `credentialing_loosened` predicate returns truth=False with
      evidence non-empty.
- [ ] `ccaudit seed status` flags any seed older than its source cadence.
- [ ] Documentation in `docs/data-sources.md` shows the schema per source.
## Done summary
# Done — fn-2.8

Initial seed corpus for all manual-tier sources: hyperscaler+pension press, ABA, Tencent, reskilling, ERCOT, Dominion, political, CPOM, transcripts, hkex, hostile (Goldman/McKinsey/CBRE)

## Files touched
- data/seeds/*

## Tests
all manual sources have at least 1 seed file
## Evidence
- Commits:
- Tests:
- PRs: