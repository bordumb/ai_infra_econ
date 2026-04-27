# fn-3.9 Prior-art feedback loop: discovered priors auto-incorporate

## Description
# fn-3.9 — Prior-art feedback loop

The `prior_art_hunter` critique pass discovers candidate-preempting
papers via Semantic Scholar. fn-2.10 wires the LLM call but the
discoveries don't feed back into the audit; the same `prior_art.yaml`
runs again next quarter. The audit doesn't get sharper.

## What

1. After `ccaudit prior-art` runs, parse the output for evaluations
   with `priority_strength >= 0.7` (configurable threshold).
2. New CLI: `ccaudit prior-art propose-merge`
   - Reads `artifacts/prior_art.json`.
   - Filters to high-priority discoveries not already in
     `config/prior_art.yaml`.
   - Writes `artifacts/prior_art.yaml.proposed.delta` (a YAML
     fragment in the same shape as `prior_art.yaml`).
3. New CLI: `ccaudit prior-art merge [--proposal <path>]`
   - Operator-invoked. Merges proposed priors into
     `config/prior_art.yaml` with a backup.
   - Marks merged priors with `discovered_in_quarter: <YYYY-QN>`
     for traceability.
4. **Quarterly cap**: configurable max priors merged per quarter
   (default 5) to prevent ballooning.
5. **Re-audit on merge**: after merging, the next `delta-audit` run
   includes claim×prior pairs for the new priors automatically (they
   inherit the existing `delta_against` field that the LLM
   evaluation suggests).
6. **Quarterly report section**: "Newly discovered priors" lists
   priors discovered this quarter, their priority strength, and
   their delta-audit verdict.

## Reuse points

- Existing `prior_art.yaml` schema unchanged.
- `delta_audit` runner consumes the merged YAML transparently.
- LLM client + `evaluate_priority_against_claim` from fn-2.10
  (which lands in `src/ccaudit/adversarial/prior_art.py`).

## Edge cases

- **Citation-graph noise**: low-quality papers will get high
  `priority_strength` from over-confident LLM responses. Mitigation:
  require both `priority_strength >= 0.7` AND human-readable
  `rationale` text length >= some minimum (filter for substantive
  rationales).
- **Duplicate priors**: dedupe by S2 ID + DOI + arxiv ID before
  proposing.
## Acceptance
# Acceptance — fn-3.9

- [ ] `ccaudit prior-art propose-merge` writes
      `artifacts/prior_art.yaml.proposed.delta` after a
      `prior-art` run.
- [ ] `ccaudit prior-art merge` updates `config/prior_art.yaml`
      with a `.bak` backup.
- [ ] Newly merged priors carry `discovered_in_quarter:` metadata.
- [ ] Quarterly cap respected (no more than configured priors merged
      per run).
- [ ] Quarterly report has a "Newly discovered priors" section.
- [ ] Tests in `tests/adversarial/test_prior_art_merge.py` for
      filter / dedupe / merge / cap.
- [ ] `uv run pytest -q` green.
## Done summary
# Done — fn-3.9

Prior-art feedback loop: propose_merge filters by priority, merge_proposal appends with backup

## Files touched
- src/ccaudit/adversarial/feedback.py
- tests/test_prior_art_feedback.py

## Tests
tests passed
## Evidence
- Commits:
- Tests:
- PRs: