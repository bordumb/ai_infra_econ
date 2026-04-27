# fn-4.5 Pre-registration discipline: predictions.lock.json + ratchet diff log + Lakatos guard

## Description
# fn-4.5 — Pre-registration discipline

Without an immutable record of "what predictions and thresholds were
promised on the essay's commit date," every subsequent ratchet (fn-3.7)
is potentially indistinguishable from defensive goalpost-moving
("ad hoc rescue" in Lakatos's terms). This is the gating task for fn-4
— baselines and calibration depend on knowing what the essay actually
promised.

## What

1. New CLI: `ccaudit prereg snapshot` (operator-invoked, gated):
   - Reads current `docs/essay.md`, `config/predictions.yaml`,
     `config/claims.yaml`, `config/empirical_anchors.yaml`.
   - Computes sha256 of each.
   - Writes immutable `predictions.lock.json`:
     ```json
     {
       "snapshot_at": "2026-04-27T01:00:00Z",
       "snapshot_by": "brian.s.deely@gmail.com",
       "essay_sha256": "...",
       "predictions_yaml_sha256": "...",
       "claims_yaml_sha256": "...",
       "anchors_yaml_sha256": "...",
       "predictions_frozen": [
         {
           "id": "P1_hyperscaler_capex_revision",
           "tier": 1, "confidence": 0.60,
           "thresholds": {...},
           "window": {...}
         }
       ]
     }
     ```
   - File is set read-only after write (via `chmod 0444`).
   - Re-running snapshot creates a new versioned file
     (`predictions.lock.<YYYY-MM-DD>.json`); the original is never
     mutated.
2. New CLI: `ccaudit prereg diff` — compares current
   `predictions.yaml` against the latest lock. Outputs
   `artifacts/ratchet_diff_log.md` with every threshold change
   between snapshot and now, with timestamps.
3. **Lakatos guard**: every diff entry is classified:
   - **Tightening**: threshold becomes more restrictive
     (P1 cut threshold from -10% to -8%). Stricter against the essay.
     OK; informative.
   - **Loosening**: threshold becomes less restrictive
     (P1 cut threshold from -10% to -12%). Forbidden by prompt
     ("must not allow users to suppress disconfirming results"); the
     CLI exits non-zero on detection unless an operator-supplied
     `--allow-loosening "<reason>"` flag is provided. Logged
     prominently.
   - **Scope change**: new prediction added, or existing prediction's
     window extended. Flagged.
4. Report integration: every quarterly report includes a
   "Ratchet diff log" section. If any loosening was applied, it
   appears in red with the operator's stated reason.
5. **fn-3.7 integration**: the ratchet's `apply` step writes its
   change to `ratchet_diff_log.md` automatically and refuses to
   apply if the proposed change is a loosening.

## Reuse points

- Existing yaml configs unchanged; snapshot is read-only mirror.
- File `chmod 0444` is portable on macOS/Linux.

## Edge cases

- Snapshot before fn-3.7 ratchet exists: bootstrap by snapshotting
  the current state today; declare today's date as
  `essay_baseline_date`.
- Window expiry: when a prediction's window closes, no further
  ratchet is applied to it; record this in the diff log.
## Acceptance
# Acceptance — fn-4.5

- [ ] `ccaudit prereg snapshot` writes `predictions.lock.json` with
      sha256 + frozen prediction shape; file is read-only after write.
- [ ] Re-running snapshot creates a versioned file without mutating
      the original.
- [ ] `ccaudit prereg diff` writes `artifacts/ratchet_diff_log.md`
      with classified changes (tighten / loosen / scope).
- [ ] Loosening a threshold without `--allow-loosening` exits
      non-zero and is logged.
- [ ] fn-3.7 `ratchet apply` refuses to apply a loosening proposal.
- [ ] Quarterly report includes "Ratchet diff log" section with red
      flagging of any loosening.
- [ ] Tests in `tests/prereg/test_snapshot.py` cover snapshot,
      versioning, immutability, diff classification.
- [ ] `uv run pytest -q` green.
## Done summary
# Done — fn-4.5

Pre-registration discipline: immutable predictions.lock.json (read-only), diff classifier (tighten/loosen/scope), Lakatos guard refuses loosening

## Files touched
- src/ccaudit/prereg.py
- src/ccaudit/cli.py
- tests/test_prereg.py

## Tests
tests/test_prereg.py 5 passed
## Evidence
- Commits:
- Tests:
- PRs: