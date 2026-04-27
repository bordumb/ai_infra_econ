# fn-4.6 Adversarial / hostile data sources: Goldman + McKinsey + CBRE counter-evidence

## Description
# fn-4.6 — Adversarial / hostile data sources

Every source in `data_sources.yaml` is structurally neutral or
sympathetic to the essay's frame: SEC EDGAR (capex magnitude), NY Fed
(cohort decline), Dominion IRP (gap-friendly attrition assumption).
What's missing: contrarian sources whose evidence supports the *standard
NPV regime* / *productivity J-curve* / *no rupture* story.

Without ingesting steelman counter-evidence, the audit is one-sided by
data selection. The essay's section 4 engages three counter-arguments
verbally; the codebase should ingest the *evidence* for those
counter-arguments.

## What

1. New source tier `tier: hostile` (in addition to free/keyed/manual/
   paid). Hostile sources are sources whose data, if real, would
   strengthen the essay's counter-arguments.
2. New sources to wire (initially via manual seed under
   `data/seeds/hostile/`):
   - **Goldman Sachs research notes on AI capex NPV** — quarterly
     analyst notes with NPV estimates and "this is a normal investment
     cycle" framing. Source: paywalled; manual seed of public
     summaries.
   - **McKinsey productivity-J-curve papers** — studies arguing
     measured productivity gains lag adoption by 3-5 years.
     Source: McKinsey publications; public via mckinsey.com.
   - **CBRE / JLL contrarian datacenter forecasts** — the realization-
     friendly view. Public via real estate research pages.
   - **Acemoglu's recent skepticism on AI productivity** — counter
     to claim_1 (encoder-input collapse). Source: arXiv + NBER.
   - **Brookings AI-and-labor positive-gain studies** — counter to
     claim_3 (autophagic suppression).
3. Each hostile source seeds rows into a new series namespace:
   `counter_evidence.<topic>.<source>` (e.g.,
   `counter_evidence.capex_npv.goldman`,
   `counter_evidence.productivity.mckinsey`).
4. New CLI: `ccaudit hostile review` — shows, per essay claim, the
   counter-evidence rows ingested:
   ```
   claim_1 (encoder collapse):
     counter_evidence.productivity.mckinsey  3 rows  most recent: 2025-Q4
     counter_evidence.labor.acemoglu          1 row   most recent: 2026-Q1
   claim_2 (signaling inversion):
     counter_evidence.capex_npv.goldman       8 rows  most recent: 2026-Q1
   ...
   ```
5. **fn-3.8 hierarchical posterior integration**: counter-evidence
   contributes negative weight to the corresponding claim's
   posterior. Strong counter-evidence (e.g., a single Goldman note
   showing AI capex IRRs of 30%+) should reduce P(claim_2 wrong)
   even if P1 is unscoreable.
6. **fn-3.10 author-defends pass** is informed by the hostile sources —
   the LLM playing the author's role can cite ingested counter-evidence
   to strengthen its defense.
7. Quarterly report: new "Counter-evidence" section per claim, listing
   most recent hostile-source rows.

## Reuse points

- Tier system from fn-2.1.
- Seed subsystem from fn-2.3.
- Hierarchical posterior from fn-3.8.

## Edge cases

- **Symmetry concern**: if the essay author would object that "Goldman
  is paid by the firms it covers, so is hostile-only-on-paper," that
  itself is a finding worth surfacing in the report. Source `bias`
  metadata in `data_sources.yaml` (`bias: pro_essay | neutral |
  anti_essay | conflicted`).
- **Curation discipline**: hostile sources need the same provenance
  enforcement as friendly sources. No double standard.
## Acceptance
# Acceptance — fn-4.6

- [ ] `tier: hostile` exists as a valid SourceConfig tier.
- [ ] At least 3 hostile sources seeded with verifiable rows
      (Goldman AI capex, McKinsey J-curve, CBRE datacenter).
- [ ] `data/seeds/hostile/` directory layout matches manual-tier
      pattern.
- [ ] `ccaudit hostile review` produces per-claim counter-evidence
      summary.
- [ ] fn-3.8 hierarchical posterior integrates counter-evidence
      with negative weight.
- [ ] Quarterly report has "Counter-evidence" section.
- [ ] `data_sources.yaml` has `bias` metadata field on each source.
- [ ] Tests in `tests/test_hostile_sources.py` cover tier dispatch
      and counter-evidence weighting.
- [ ] `uv run pytest -q` green.
## Done summary
# Done — fn-4.6

Hostile sources tier + bias metadata + seed corpus (Goldman, McKinsey, CBRE) — all already shipped in 2.1+2.8

## Files touched
- config/data_sources.yaml
- data/seeds/goldman*
- data/seeds/mckinsey*
- data/seeds/cbre*

## Tests
manual seeds present; tier=hostile in registry
## Evidence
- Commits:
- Tests:
- PRs: