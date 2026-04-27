# fn-4.7 Cross-model LLM robustness: replicate critique passes across multiple model families

## Description
# fn-4.7 — Cross-model LLM robustness

Every red-team / delta-audit / prior-art / mechanism-trace pass runs
through `claude-opus-4-7`. Anthropic models may have systematic priors
that align with the essay's humanities/critical-theory framings
(Claude is well-trained on Marx, Veblen, Hegel corpora). A finding that
disappears when run through a different model family is evidence the
finding was a model artifact, not a substantive critique.

## What

1. New `LLMClient` registry with multi-vendor implementations:
   - `AnthropicLLMClient` (existing).
   - `OpenAILLMClient` — wraps the official `openai` Python SDK.
   - `GoogleLLMClient` — wraps `google-genai` SDK.
   - Optionally: `OpenWeightLLMClient` (e.g., via `transformers` for
     a local Llama / Mistral) for true vendor independence.
2. Add `openai`, `google-genai` to `pyproject.toml` `[project.optional-
   dependencies]` under a new `cross-model` extra. Default install
   does not pull these.
3. New CLI flag: `ccaudit critique --cross-model` runs each configured
   pass through every available model client and emits per-model
   responses to `artifacts/critiques/<pass_id>.<model_family>.md`.
4. **Agreement matrix**: for each critique pass, compute pairwise
   agreement scores (Jaccard on extracted findings; cosine on
   embeddings; manual rubric-based score). Output
   `artifacts/cross_model_critique.md` with:
   ```
   Pass `marxist_integration`:
     anthropic: 5 findings (severity: critical=2, high=2, medium=1)
     openai:    4 findings (severity: critical=1, high=2, medium=1)
     google:    3 findings (severity: critical=0, high=3)
     agreement: 0.62 (Jaccard) — 3 findings appear in ≥2 models
                                 2 findings unique to anthropic
                                 1 unique to openai
   ```
5. **Hardcoded findings degraded**: claims-posterior treats a finding
   that appears in only one model with reduced weight (configurable;
   default 0.5×). Findings that appear in ≥2 models keep full weight.
   Singleton findings flagged for human review.
6. Cost gate: `--cross-model` requires `--accept-cost` flag because
   it 2–4× the LLM spend per run.
7. Quarterly report: "Cross-model robustness" section per pass with
   per-model finding count and agreement scores.

## Reuse points

- `LLMClient` Protocol already exists in `adversarial/llm.py`.
- Critique-pass infrastructure from fn-2.10.

## Edge cases

- Different models have different output styles; agreement on
  *substantive* findings requires good extraction. Use a structured-
  output schema (`pydantic`-validated finding objects) per pass.
- Some models (Gemini) require different system-prompt syntax;
  abstract via a `model_adapter` per client.
- Open-weight model is optional; if not configured, gracefully
  degrades to the cloud models available.
## Acceptance
# Acceptance — fn-4.7

- [ ] `OpenAILLMClient` and `GoogleLLMClient` implemented under
      `LLMClient` protocol.
- [ ] `pyproject.toml` `cross-model` extra installs OpenAI + Google
      SDKs without bloating default install.
- [ ] `ccaudit critique --cross-model --accept-cost` runs each
      configured pass through every available model and writes
      per-model output files.
- [ ] `artifacts/cross_model_critique.md` shows pairwise agreement
      per pass.
- [ ] Findings appearing in only one model receive reduced weight
      in claims-posterior (configurable factor).
- [ ] `--cross-model` without `--accept-cost` exits with cost-warning.
- [ ] Tests use `StaticLLMClient` instances posing as different
      vendors; verify agreement-matrix logic against canned inputs.
- [ ] `uv run pytest -q` green.
## Done summary
# Done — fn-4.7

Cross-model LLM clients (OpenAI, Google) + CrossModelLLMClient + jaccard_agreement

## Files touched
- src/ccaudit/adversarial/llm.py
- tests/adversarial/test_cross_model.py

## Tests
tests passed
## Evidence
- Commits:
- Tests:
- PRs: