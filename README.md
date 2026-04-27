# ccaudit — verification & falsifiability infrastructure for an essay

This repository is **infrastructure for adversarially auditing the claims in a
paper**. The paper argues that the AI capital regime visible in the OECD
economies in 2026 is the late phase of a longer-running cognitive-capitalist
accumulation pattern, derivable from Marx, Veblen, and Hegel as a single
coupled system. The codebase exists to put each of that paper's substantive
claims and committed predictions under continuous, automated, falsifiable
test.

The artifacts under audit live in `docs/essays/`:

- `docs/essays/revised_essay.md` — the current version of the essay
- `docs/essays/initial_essay.md` — the prior version, retained for diff
- `config/predictions.yaml` — the ten committed predictions, machine-readable
- `config/claims.yaml` — the four substantive claims plus their killshot register

## What the infrastructure does

```mermaid
flowchart TD
    Essay[/"Essay under audit
    docs/essays/revised_essay.md"/]
    Configs[("config/
    predictions · claims
    anchors · priors")]
    Sources["Public data sources
    SEC EDGAR · NY Fed · BLS
    IEA · utility filings · NBIM"]
    Seeds[("data/seeds/
    manual corpora")]

    Sources --> Ingest
    Seeds --> Ingest
    Ingest --> Store[("DuckDB
    series store")]

    Configs --> Score
    Configs --> Anchors
    Configs --> Critique
    Configs --> PriorArt
    Essay --> Critique
    Essay --> PriorArt
    Store --> Score
    Store --> Anchors

    Score["1. Score predictions
    predicates → verdict
    falsified / unscoreable / not"]
    Anchors["2. Anchor drift
    essay numbers vs live series"]
    Critique["3. Red-team passes
    8 hostile LLM lenses
    via Anthropic"]
    PriorArt["4. Prior-art audit
    OpenAlex citation graph
    + LLM priority scoring"]

    Score --> Claims["5. Bayesian claim update
    killshot register
    P(claim wrong)"]

    Score --> Report
    Anchors --> Report
    Critique --> Report
    PriorArt --> Report
    Claims --> Report

    Report[/"artifacts/quarterly_report.md
    + history snapshot"/]
    Report -. diff successive runs .-> Report

    classDef input fill:#fef3c7,stroke:#d97706
    classDef output fill:#d1fae5,stroke:#059669
    class Essay,Configs,Sources,Seeds input
    class Report output
```

The pipeline produces, on every run, a single quarterly report
(`artifacts/quarterly_report.md`) that holds the essay accountable along five
independent axes:

1. **Live falsification status of every prediction.** Each of the ten
   predictions in the essay maps to a `predicate` in
   `src/ccaudit/predictions/conditions.py` that scores against ingested data
   from public sources (SEC EDGAR, NY Fed, BLS, IRENA/IEA, Dominion/ERCOT
   utility filings, Norges Bank holdings disclosures, etc.). A prediction is
   *falsified*, *unscoreable*, or *not falsified* with a probability and a
   robustness rating (robust / fragile / unscoreable) under perturbation.
2. **Empirical-anchor drift detection.** The named numbers in the essay
   (Bain's $800B revenue gap; Pave's 6.8% Gen Z share; Dominion's 47 GW
   contracted load; the Brynjolfsson–Chandar–Chen 22–25 cohort decline;
   Norges Bank's H2 2025 trim) are re-verified against live series and the
   delta is reported.
3. **Adversarial red-team passes.** Eight hostile expert lenses
   (information theorist, dynamical-systems specialist, ecologist, financial
   economist, empirical labor economist, Marxist reader, prior-art hunter,
   essay-author defending) are run via LLM against frozen prompts in
   `prompts/`. Each pass produces a structured critique report.
4. **Prior-art audit via OpenAlex.** Every named prior in the essay is
   resolved to an OpenAlex Work ID and the citation graph is traversed for
   papers that may anticipate the essay's "original" contribution. Each
   candidate is LLM-evaluated for priority strength against the specific
   claim it might preempt.
5. **Bayesian claim-update.** A killshot register couples specific
   predictions to specific claims, so a falsified prediction propagates to a
   posterior P(claim wrong). The headline of the report is the average
   `P(wrong)` across the four claims and the count of active killshots.

A clean across-the-board confirmation of the essay is treated as a failure
mode of the audit, not a success: the response is to increase the
aggressiveness of testing until something breaks. Run history under
`artifacts/history/` lets you diff successive runs to see what moved.

## Quick start

```bash
just run                # end-to-end pipeline; writes artifacts/quarterly_report.md
just diff               # diff last two history snapshots
just history-list       # show all run snapshots
```

The default run uses fake LLM responses so it works offline. Set
`ANTHROPIC_API_KEY` for real critique passes; set `OPENALEX_MAILTO` for
polite-pool routing on prior-art lookups.

```bash
ANTHROPIC_API_KEY=sk-... \
OPENALEX_MAILTO=you@example.com \
just run
```

If you hit Anthropic concurrent-connection rate limits during prior-art
evaluation, dial down the per-step concurrency:

```bash
CCAUDIT_LLM_CONCURRENCY=2 just run
```

---

## Reading the output

After `just run` completes, the artifacts are under `artifacts/`:

| File | What it tells you |
|---|---|
| `quarterly_report.md` | The headline. Average claim P(wrong); active killshots; coverage; red-team summaries; prior-art findings. |
| `claims_posterior.json` | Per-claim posterior P(wrong) with killshot status. |
| `predictions/*.md` | Per-prediction falsification verdict, evidence used, sub-predicate breakdown. |
| `anchor_drift.md` | Each named anchor in the essay, current value vs. essay value, percentage drift. |
| `prior_art.json` | OpenAlex citing-paper candidates per claim, LLM-scored for priority. |
| `mechanism_traces.md` | For each falsified prediction, an LLM verdict on whether the failure mechanism matches the essay's stated mechanism. |
| `model_comparison.json` | Bayesian comparison of Rosenzweig–MacArthur vs. alternative ecological models. |
| `formal_adequacy.md` | Whether each formal apparatus actually constrains its predictions. |
| `coverage.json` | Which data sources contributed; which were skipped (no creds / manual / paid). |
| `timings.json` | Per-step duration and exit code. |
| `history/<UTC>/` | Frozen snapshot of every artifact at run time. |
| `atlases/*.html` | Plotly visualizations of stress-sweep breakage surfaces. |

---

## Architecture

- **Configuration is the parameter surface.** Adding a new entity, prediction,
  or critique pass = editing YAML under `config/`. No new Python.
- **Functional by default.** Pure functions; OOP confined to Pydantic models,
  protocols, frozen dataclasses, context managers, and Typer commands.
- **Side effects at the boundary.** HTTP, DuckDB, LLM clients are passed in;
  modules consume them, modules don't construct them.

```
config/                   # parameterization (no python)
  predictions.yaml        # the ten predictions + falsification conditions
  claims.yaml             # four claims + killshot register mapping predictions → claims
  data_sources.yaml       # tiered source registry (free / keyed / manual / paid / hostile)
  empirical_anchors.yaml  # named numbers in the essay to drift-check
  prior_art.yaml          # named priors per claim
  critique_passes.yaml    # red-team pass roster
src/ccaudit/
  apparatus/              # Shannon channel + Rosenzweig predator-prey + coupling
  predictions/            # generic scoring over predictions.yaml
  data/                   # ingestion, parsing, storage (DuckDB)
  adversarial/            # LLM critique, prior-art (OpenAlex), delta audit
  stress/                 # parameter sweep, sensitivity, breakage atlas
  reporting/              # dashboard, critique markdown, atlas viz
  claims/                 # Bayesian posterior with killshot register
  cli.py                  # typer entry point
prompts/                  # red-team templates (frozen)
tests/                    # unit + integration (180+ tests)
data/seeds/               # manual-tier seed corpora (per source)
docs/essays/              # the essays under audit
artifacts/                # outputs (gitignored except history)
```

## Step-by-step (instead of `just run`)

```bash
uv sync --extra dev
uv run ccaudit check-config                      # validate every YAML against schema
uv run ccaudit ingest --all                      # pull from all configured sources
uv run ccaudit score                             # run predicates against ingested data
uv run ccaudit anchors-verify                    # drift-check named anchors
uv run ccaudit stress apparatus --name ecology   # parameter sweep
uv run ccaudit critique                          # red-team passes (uses ANTHROPIC_API_KEY)
uv run ccaudit prior-art                         # OpenAlex citation-graph audit
uv run ccaudit mechanisms-verify                 # mechanism-trace for falsified preds
uv run ccaudit claims-update                     # Bayesian posterior update
uv run ccaudit report                            # write quarterly_report.md
```

## Tiered data sources

The audit explicitly distinguishes data sources by accessibility, not by
quality, so a partial run with no API keys still produces a real report:

| Tier | Examples | Behavior when unavailable |
|---|---|---|
| `free` | SEC EDGAR, NY Fed, BLS QCEW, EIA, IEA | Always attempted |
| `keyed` | Anthropic (LLM), Yahoo finance, BLS keyed | Skipped with a warning |
| `manual` | Dominion IRP, ERCOT queue, NBIM holdings | Loaded from `data/seeds/<source>/<as-of>.json` |
| `paid` | Pitchbook | Skipped unless `--strict-paid` |
| `hostile` | Sources actively biased against the essay's frame | Loaded with a known-bias annotation |

`coverage.json` reports which tiers contributed and which were skipped.

## Live LLM and prior art

Two integrations talk to external services:

- **Anthropic API** for red-team critique and prior-art LLM evaluation. Set
  `ANTHROPIC_API_KEY`. Concurrent-connection rate limits are bounded by
  `CCAUDIT_LLM_CONCURRENCY` (default 4).
- **OpenAlex** for citation-graph traversal of named priors. No API key
  required; `OPENALEX_MAILTO` is recommended for polite-pool routing.
  Optional `OPENALEX_API_KEY` raises quota.

See `.env.example` for the full set.

## What "success" means here

The codebase succeeds when it produces, on cadence:

1. A live count of currently-falsified predictions.
2. A breakage atlas of where the formal apparatuses fail under perturbation.
3. A quarterly adversarial critique (red-team + delta + prior-art).
4. A Bayesian model-comparison of Rosenzweig vs. alternative ecological models.
5. A Bayesian update on the four substantive claims given current evidence.

Clean confirmation across the board = increase aggressiveness of testing
until something breaks.

## License & contributing

Issues and PRs welcome. The audit is most useful when its hostile-prompt
roster is broad; new red-team passes (a different theoretical school, a
different empirical specialism) can be added by editing
`config/critique_passes.yaml` and dropping a template under `prompts/`.
