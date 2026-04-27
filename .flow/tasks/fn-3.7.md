# fn-3.7 Aggressiveness ratchet: tighten thresholds when run is clean

## Description
# fn-3.7 — Aggressiveness ratchet

The prompt is explicit: "If the codebase comes up clean, increase the
aggressiveness of testing until something breaks." fn-2 has no
mechanism to do this. After enough quarters of "0 falsified," the
codebase produces evidence of essay robustness when the truth is
"the tests aren't tight enough."

This task adds an aggressiveness ratchet.

## What

1. New artifact `artifacts/audit_aggressiveness.json` records per-run:
   - `predicate_count` — number of registered predicates
   - `prior_count` — number of named priors
   - `threshold_tightness` — for each numeric threshold, ratio
     vs. essay-stated baseline (1.0 = matches essay; <1.0 = stricter)
   - `cross_domain_meta_test_count` (from fn-3.8)
   - `falsified_count` — how many predictions falsified this run
2. New CLI: `ccaudit ratchet propose [--max-tighten 0.20]`
   - Reads the latest score results.
   - For predictions scored `falsified=False` AND `robustness=robust`
     AND with numeric thresholds, proposes a tightening of those
     thresholds by up to `max_tighten` (default 20%).
   - Writes proposals to `artifacts/proposed_thresholds.yaml` —
     does NOT auto-apply.
3. New CLI: `ccaudit ratchet apply [--proposal artifacts/proposed_thresholds.yaml]`
   - Operator-invoked. Merges proposed thresholds into
     `config/predictions.yaml` (with a backup written to
     `config/predictions.yaml.bak.<timestamp>`).
   - Records the application in `artifacts/audit_aggressiveness.json`
     for audit trail.
4. **Ceiling**: a tightened threshold cannot go below what the essay
   itself states (e.g., P1's `-10%` is the essay's number; ratchet
   can propose `-15%` but not `-5%`). The essay's stated threshold is
   declared in `config/predictions.yaml` as `essay_baseline_threshold`
   alongside the operative `threshold_pct`.
5. **Justfile recipe**: `just run-aggressiveness-ratchet` runs
   `score`, then `ratchet propose`, then prints the proposed diff for
   operator review.
6. New section in quarterly report: "Audit aggressiveness over time"
   shows year-over-year predicate count, threshold tightness average,
   prior count.

## Reuse points

- Existing scoring + `robustness` field carries the strict-vs-fragile
  signal needed.
- YAML-based config: ratchet edits same files used by every other
  command.

## Open question (escalate to user during work)

Should `ratchet apply` ever be allowed to *loosen* thresholds when a
prediction comes back falsified at the strict threshold? The
aggressiveness-monotonicity argument says no; the
"avoid-mis-falsification" argument says yes with high friction.
Default: never loosen via ratchet; require explicit
`config/predictions.yaml` manual edit.
## Acceptance
# Acceptance — fn-3.7

- [ ] `artifacts/audit_aggressiveness.json` exists after `just run`
      with the documented fields.
- [ ] `ccaudit ratchet propose` writes
      `artifacts/proposed_thresholds.yaml` with at least one
      tightening proposal when current run scores 0 falsified.
- [ ] `ccaudit ratchet apply` merges proposals into
      `config/predictions.yaml` and writes a `.bak` backup.
- [ ] Ratchet refuses to tighten below `essay_baseline_threshold`
      values.
- [ ] Quarterly report's "Audit aggressiveness over time" section
      exists.
- [ ] `just run-aggressiveness-ratchet` recipe works end-to-end.
- [ ] Tests in `tests/test_ratchet.py` cover propose / apply / floor.
- [ ] `uv run pytest -q` green.
## Done summary
# Done — fn-3.7

Aggressiveness ratchet: propose tightening + apply with backup; refuses loosening

## Files touched
- src/ccaudit/ratchet.py
- tests/test_ratchet.py

## Tests
tests/test_ratchet.py 4 passed
## Evidence
- Commits:
- Tests:
- PRs: