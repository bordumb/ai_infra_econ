# artifacts/ — index
Read `quarterly_report.md` first; everything else is supporting.

- **`anchor_drift.json`** — structured anchor results
- **`anchor_drift.md`** — essay-anchor drift report (verified vs manual)
- **`atlases/`** — interactive HTML breakage atlases (channel/ecology/coupling)
- **`baselines.json`** — essay vs random/coin/persistence Brier scores
- **`calibration.json`** — Brier + ECE + reliability bins (status field flags insufficient N)
- **`calibration.md`** — human-readable calibration report
- **`claim_coherence.json`** — joint-consistency check across claim coupling graph
- **`claim_coherence.md`** — incoherent-pair report
- **`claims_posterior.json`** — Bayesian posterior P(wrong) per claim
- **`claims_posterior.md`** — human-readable posterior table
- **`coverage.json`** — coverage rollup + data_depth metric
- **`critiques/`** — per-pass red-team LLM critiques
- **`delta_audit.json`** — claim × prior pairwise LLM audit
- **`essay_drift.md`** — essay text vs snapshot — drift detection
- **`formal_adequacy.md`** — channel + ecology adequacy probes
- **`framing_classifications.json`** — earnings-call framing per transcript (LLM)
- **`manifest.json`** — per-source ingest status + run metadata
- **`mechanism_traces.md`** — right-outcome vs right-mechanism verdicts (LLM)
- **`model_comparison.json`** — ecology RHS variants ranked by AIC (real vs synthetic-tagged)
- **`multiple_comparisons.json`** — raw + Bonferroni/Holm/BH-FDR adjusted p-values + power_warning
- **`predictions/`** — per-prediction drilldown markdown (one file per P*)
- **`proposed_thresholds.yaml`** — ratchet's tightening proposals (review before apply)
- **`quarterly_report.md`** — consolidated headline report (read this first)
- **`ratchet_diff_log.md`** — threshold changes since pre-reg lock
- **`sensitivity/`** — Sobol decomposition per apparatus
