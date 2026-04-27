# Prompt: Build an Adversarial Testing Codebase for *A Theory of Cognitive Capitalism's Terminal Phase*

## Mission

Build a Python codebase whose purpose is to **break the essay**, not to support it. The codebase succeeds when it produces evidence the essay's claims are wrong, weak, unfalsifiable, or already-stated-by-someone-else. It fails when it returns clean confirmation across the board, because clean confirmation in a system this complex is almost always evidence of insufficiently aggressive testing rather than of correctness.

This is not a replication study. This is an adversarial audit. Treat the essay as a hypothesis under hostile review, and build the testing infrastructure a hostile reviewer would build if they had unlimited time.

The essay (`essay.md`) and pre-commitment document (`pre_commitment.md`) are the artifacts under test. Read both in full before writing any code. The essay's six original claims and ten committed predictions are the targets. The technical apparatuses (Shannon channel-capacity formalization, Rosenzweig-MacArthur predator-prey) are also targets — formalisms that look rigorous can fail under perturbation, and finding those failure modes is part of the work.

## Stance

The codebase is built around a single discipline: **every test must be capable of failing.** A test that cannot fail is not a test. A monitoring dashboard that cannot show a trend that contradicts the model is decorative. A simulation that confirms the model under all parameter values has not tested the model.

The codebase has three jobs:

1. **Stress the formal apparatuses** until they break, and characterize the parameter regions where they break.
2. **Score the ten predictions live** against named empirical indicators, with falsification conditions implemented exactly as the essay states them — no looser, no tighter.
3. **Adversarially critique the originality claims** against the prior-art audit's named priors, using citation-graph and adversarial-LLM techniques to find papers the audit missed and arguments the essay underestimates.

## Architecture: parameterized and functional

Two design rules apply throughout. They are non-negotiable.

### Rule 1: Everything that varies is a parameter, not a code structure.

A file named `china_capex.py` bakes "China" into the code structure. The country becomes part of the import path. Adding India requires writing a new file. This is decorative configurability — it looks structured but the structure hides where variation actually lives.

The correct pattern: a single `corporate_capex.py` module exposing pure functions parameterized by entity, jurisdiction, and reporting regime. Country lists, ticker lists, filing-format mappings, parsing rules — all of these live in YAML/TOML configuration files under `config/`. Adding a country means editing config, not writing code.

This applies recursively. There is no `microsoft_capex.py` and no `alibaba_capex.py`. There is no `nbim_holdings.py` and no `calpers_holdings.py`. There is no `prediction_1.py` through `prediction_10.py`. Each of these would be a hardcoded parameter masquerading as a module.

What you write instead: a small set of generic, composable functions. What varies across instances lives in configuration. The configuration is itself a parameter to the functions; nothing is read from a global config singleton.

The test for whether you've done this correctly: can a reader add a new country, a new pension fund, or a new prediction *without writing any Python*? If yes, the parameterization is correct. If no, you've baked something into structure that should have been data.

### Rule 2: Functional by default. OOP only with justification.

Pure functions are the unit of composition. State is passed explicitly. Side effects (I/O, network, database writes) are isolated at the boundaries — wrapped in thin imperative shells around pure cores.

What this means concretely:

- **No classes for behavior.** No `class CapexIngester` with methods. Replace with a module of pure functions: `fetch_filings(entity_id, period, config) -> RawFilings`, `parse_capex(raw, parser_spec) -> CapexRecord`, `validate(record) -> ValidatedCapexRecord`. Compose them.
- **No inheritance hierarchies.** If you find yourself reaching for one, you've taken a wrong turn. Use sum types (Pydantic discriminated unions) or protocols (`typing.Protocol`) when polymorphism is genuinely needed.
- **No mutable global state.** No module-level singletons, no `_cache = {}` at module scope, no module-level loggers configured at import. Configuration, caches, and loggers are constructed at the entry point and threaded through calls.
- **No `self`-as-implicit-state.** Most things people write as classes are pure functions with extra ceremony. Write them as functions.

The exceptions are narrow and specific:

- **Pydantic models.** These are declarative schemas, not OOP. They have no behavior beyond validation. They are fine.
- **Protocols (typing.Protocol).** When a function takes a "thing that can be fetched from," a protocol declaring the interface is functional in spirit. Fine.
- **Frozen dataclasses.** `@dataclass(frozen=True)` for immutable value types. Fine.
- **Context managers** for resource lifetimes (database connections, HTTP sessions). Fine, because they're functional in the resource-acquisition-is-initialization sense.
- **CLI command groups.** Typer commands are technically classes under the hood; that's fine, you're not writing the class.

What is *not* fine: a `BaseDataSource` with subclasses `HyperscalerCapexSource`, `PensionHoldingsSource`, etc. That is OOP repackaging the structural rigidity of Rule 1's anti-pattern. The data-source layer is functional: a single set of functions that accept source specifications as parameters.

### Toolchain

- **uv** for environment and dependency management (`uv init`, `uv add`, `uv sync`, `uv run`)
- **pyproject.toml** as the single configuration source; no `setup.py`, no `requirements.txt`
- **ruff** for linting and formatting; one config block in pyproject.toml; line length 100
- **mypy** in strict mode for type checking
- **pytest** for tests, with `pytest-cov` for coverage and `hypothesis` for property-based testing of pure-function modules
- **Python 3.12+** (`from __future__ import annotations` everywhere; PEP 695 generics where appropriate)
- **Pydantic v2** for data models — declarative schemas only, no behavior
- **httpx** for async HTTP
- **DuckDB** for local analytical storage
- **Polars** for dataframes
- **Plotly** for interactive output; matplotlib only where Plotly cannot do the job
- **structlog** for structured logging — configured at entry points, threaded through, never module-level
- **typer** for CLI
- **PyYAML** or **tomli** for configuration parsing
- **Pydantic-Settings** for typed configuration loading

### Style

- Type hints everywhere, including return types. `Any` requires a comment explaining why.
- Docstrings in mkdocs-compatible Google style, with `Args`, `Returns`, `Raises`, and `Examples` sections.
- Comments minimal. The code should be obvious. Comments explain *why* a non-obvious thing was done, never *what*.
- No dead code. If a function is not called, delete it.

## Top-level structure

```
cognitive-capitalism-audit/
├── pyproject.toml
├── README.md
├── .python-version              # 3.12
├── .gitignore
├── config/                      # all parameterization lives here
│   ├── entities.yaml            # corporate entities (hyperscalers, Chinese big tech, etc.)
│   ├── pension_funds.yaml       # pension fund identifiers and reporting formats
│   ├── jurisdictions.yaml       # country/region metadata for periphery analysis
│   ├── credentialing_bodies.yaml
│   ├── grid_regions.yaml        # PJM, ERCOT, MISO, Dominion, etc.
│   ├── political_indicators.yaml
│   ├── predictions.yaml         # the ten predictions with falsification conditions
│   ├── apparatus_params.yaml    # default parameter ranges for stress testing
│   ├── prior_art.yaml           # named priors for delta auditing
│   ├── critique_passes.yaml     # red-team prompt configurations
│   └── data_sources.yaml        # source endpoints, parsing rules, cadences
├── src/
│   └── ccaudit/
│       ├── __init__.py
│       ├── apparatus/           # formal model implementations (pure functions)
│       │   ├── channel.py       # Shannon channel-capacity functions
│       │   ├── ecology.py       # Rosenzweig-MacArthur and alternatives
│       │   └── coupling.py      # joint system
│       ├── predictions/         # generic prediction-scoring functions
│       │   ├── models.py        # Pydantic schemas only
│       │   ├── scoring.py       # generic scoring functions, prediction-agnostic
│       │   └── conditions.py    # falsification-condition primitives
│       ├── data/
│       │   ├── ingest.py        # generic ingestion functions
│       │   ├── parsers.py       # parser primitives composed by config
│       │   ├── store.py         # DuckDB storage functions
│       │   └── schema.py        # Pydantic schemas for ingested data
│       ├── adversarial/
│       │   ├── prior_art.py     # generic citation-graph functions
│       │   ├── red_team.py      # generic LLM-as-critic functions
│       │   └── delta_audit.py   # generic delta-checking functions
│       ├── stress/
│       │   ├── sweep.py         # parameter-sweep functions
│       │   ├── sensitivity.py   # Sobol decomposition functions
│       │   └── atlas.py         # breakage-atlas generation functions
│       ├── reporting/
│       │   ├── dashboard.py
│       │   ├── critique.py
│       │   └── breakage.py
│       ├── config.py            # configuration loading (Pydantic-Settings)
│       └── cli.py               # typer entry point
├── tests/
│   ├── apparatus/
│   ├── predictions/
│   ├── data/
│   ├── adversarial/
│   ├── stress/
│   └── integration/
├── data/                        # local data; .gitignored except samples
│   ├── raw/
│   ├── processed/
│   └── samples/
├── prompts/                     # red-team prompt templates (markdown)
│   ├── pass_template.md         # generic structure
│   └── passes/                  # specific pass configs reference these
└── docs/                        # mkdocs site
    ├── index.md
    ├── apparatus.md
    ├── predictions.md
    ├── critiques.md
    └── data-sources.md
```

Note the directory shape: `src/ccaudit/data/` has four files (`ingest.py`, `parsers.py`, `store.py`, `schema.py`), not ten. The variation across data sources lives in `config/data_sources.yaml`, not in the file system.

## Configuration as the parameter surface

Configuration files are first-class. They define what the codebase operates over. Code is generic; configuration is specific.

### `config/entities.yaml`

Defines all corporate entities the codebase tracks. Each entity has an identifier, jurisdiction, ticker (or local equivalent), reporting regime (SEC EDGAR, HKEX, SSE, etc.), filing types relevant for capex extraction, fiscal-year convention, currency, and tags marking which analyses include it.

```yaml
entities:
  - id: msft
    name: Microsoft Corporation
    jurisdiction: us
    ticker: MSFT
    reporting:
      regime: sec_edgar
      filings: [10-K, 10-Q, 8-K]
      fiscal_year_end: "06-30"
      currency: USD
    tags: [hyperscaler, big_four, ai_capex_tracked]

  - id: baba
    name: Alibaba Group Holding
    jurisdiction: cn
    listings:
      - exchange: hkex
        ticker: "9988"
      - exchange: nyse
        ticker: BABA
    reporting:
      regime: sec_foreign_private_issuer
      filings: [20-F, 6-K]
      fiscal_year_end: "03-31"
      currency: CNY
    tags: [chinese_big_tech, ai_capex_tracked]

  - id: bytedance
    name: ByteDance
    jurisdiction: cn
    listings: []  # private
    reporting:
      regime: opaque
      sources: [press_disclosures, leaked_filings, third_party_estimates]
      currency: CNY
    tags: [chinese_big_tech, ai_capex_tracked, private]
    opacity_flag: true
```

The capex-ingestion function reads this config and dispatches to the appropriate parser based on `reporting.regime`. There is no Microsoft-specific code path and no Alibaba-specific code path; both are handled by the same generic function with different parsing rules.

### `config/pension_funds.yaml`

Same pattern for pension funds. Each fund has identifier, jurisdiction, AUM scale, reporting cadence, holdings-disclosure regime (13F, public top-N, annual-only), passively-managed share, and tags.

```yaml
pension_funds:
  - id: nbim
    name: Norges Bank Investment Management
    jurisdiction: no
    aum_usd_b: 2200
    reporting:
      regime: full_holdings_quarterly
      lag_months: 0
      url_pattern: "https://www.nbim.no/.../{year}-{quarter}.csv"
    passive_share: 0.65
    tags: [oecd_major, sovereign_wealth]

  - id: calpers
    name: California Public Employees' Retirement System
    jurisdiction: us
    aum_usd_b: 500
    reporting:
      regime: 13f_quarterly
      lag_months: 1
    passive_share: 0.55
    tags: [oecd_major, public_db]
```

The pension-holdings function takes a fund ID, looks up its reporting regime in config, and dispatches to the matching ingestion path.

### `config/predictions.yaml`

The ten predictions are configuration, not code. Each prediction has identifier, text, mechanism trace, tier, confidence, and a structured falsification condition referencing data series and thresholds defined elsewhere in config.

```yaml
predictions:
  - id: P1_hyperscaler_capex_revision
    tier: 1
    confidence: 0.60
    text: |
      At least one of the Big Four hyperscalers will announce a quarter-over-quarter
      capex reduction of >10% during Apr 2026 – Apr 2027, framed as efficiency,
      with negative equity-market reaction (>5% multiple compression).
    mechanism: claim_2_signaling_inversion
    window:
      start: 2026-04-01
      end: 2027-04-01
    falsification:
      type: composite_or
      conditions:
        - type: no_event
          predicate: any_entity_quarterly_capex_reduction
          parameters:
            entity_tags: [hyperscaler, big_four]
            threshold_pct: -10
            framing: efficiency
        - type: positive_market_reaction
          predicate: multiple_expansion_following_reduction
          parameters:
            window_days: 10
            threshold_pct: 5
    data_dependencies:
      - corporate_capex.quarterly
      - equity_multiples.forward_pe
      - earnings_calls.framing
```

The scoring function reads this config, resolves the data dependencies via the data layer, evaluates the predicates, and returns a scored result. The predicate names (`any_entity_quarterly_capex_reduction`, `multiple_expansion_following_reduction`) are registered functions in `predictions/conditions.py`. New predicates are added by writing one new function and registering it; new predictions are added by editing YAML alone.

### `config/critique_passes.yaml`

Red-team passes are configuration, not hardcoded prompts.

```yaml
critique_passes:
  - id: marxist_integration
    role: |
      You are a Marxist political-economist who finds the Veblenian elements
      of the essay decorative.
    instruction: |
      Identify locations in the essay where the integration of Marx with
      Veblen fails. Quote specific passages. Rank by severity.
    target_sections: [part_one_section_1_2, part_one_section_2]
    model: claude-opus-4-7
    temperature: 0.3

  - id: dynamical_systems_specialist
    role: |
      You are a dynamical-systems specialist evaluating the claim of a
      Hopf bifurcation in σ.
    instruction: |
      Identify mathematical or definitional weaknesses in the bifurcation
      claim. Verify the Jacobian conditions. Test whether σ is consistently
      defined across the apparatus and the verbal claims.
    target_sections: [part_one_section_2_4, part_one_section_3_2]
    model: claude-opus-4-7
    temperature: 0.2
```

The red-team runner reads this config, instantiates each pass, and runs it. New passes are added by editing YAML; the runner code is unchanged.

### Other configuration files

- `jurisdictions.yaml` — countries/regions for periphery analysis (UAE, Saudi, Vietnam, India, Indonesia, Qatar, etc.) with metadata: AI-FDI exposure tags, capital-account openness, sudden-stop fragility indicators, data sources for FDI flows.
- `credentialing_bodies.yaml` — state bars, medical licensing boards, CFA Institute, AICPA, with reporting cadence and rule-change source URLs.
- `grid_regions.yaml` — PJM, ERCOT, MISO, Dominion territory, etc., with capacity-auction sources, interconnection-queue sources, datacenter-load forecast sources.
- `political_indicators.yaml` — university-governance trackers, professional-association rule-change feeds, media-trust polling sources, election platform-tracking.
- `apparatus_params.yaml` — default parameter ranges for the formal apparatuses, including the parameter regions to sweep in stress testing.
- `prior_art.yaml` — the named priors with their delta claims, structured as machine-readable comparison targets for the delta-audit module.
- `data_sources.yaml` — the master source registry, mapping data-series names (referenced from predictions) to ingestion functions and parsing rules.

## Component-by-component requirements

### 1. The formal apparatuses (`src/ccaudit/apparatus/`)

Implement Apparatus 1 (Shannon channel-capacity) and Apparatus 2 (Rosenzweig-MacArthur predator-prey) as pure-function modules. Then break them.

**`channel.py` — Apparatus 1.**

A module of pure functions:

```python
def channel_capacity(
    variance: float,
    kappa: float,
    c0: float,
) -> float: ...

def task_distribution_variance(
    distribution: TaskDistribution,
    substitution: SubstitutionVector,
) -> float: ...

def predict_pipeline_degradation(
    distribution: TaskDistribution,
    substitution: SubstitutionVector,
    capacity_params: CapacityParams,
    promotion_baseline: float,
) -> DegradationPrediction: ...
```

`TaskDistribution`, `SubstitutionVector`, `CapacityParams` are Pydantic models. The functions are pure; no module state, no I/O. Configuration loads task distributions from YAML — the M&A-junior-associate distribution is a config entry, not hardcoded. New professions are added by editing config.

Stress testing happens via the generic `stress/sweep.py` functions, parameterized by the apparatus function and parameter ranges. The sweep finds:

- Parameter regions where the model produces no pipeline degradation despite high α.
- Sensitivity to the variance functional form (test linear, concave, convex, threshold-step alternatives, all defined in config).
- Adversarial inputs where AI substitution increases rather than decreases input variance, with plausibility scoring.

**`ecology.py` — Apparatus 2.**

```python
def rosenzweig_macarthur_rhs(
    state: tuple[float, float],
    params: EcologyParams,
) -> tuple[float, float]: ...

def simulate(
    rhs: Callable,
    initial: tuple[float, float],
    t_span: tuple[float, float],
    params: EcologyParams,
) -> Trajectory: ...

def find_hopf_threshold(
    params: EcologyParams,
    sweep_param: str,
    sweep_range: tuple[float, float],
) -> HopfResult: ...

def classify_dynamics(trajectory: Trajectory) -> DynamicsClass: ...
```

The same `simulate` function operates on alternative ecological models — Lotka-Volterra, ratio-dependent (Arditi-Ginzburg), MacArthur consumer-resource, Goodwin, Wang-Hu — by accepting a different RHS function. The RHS functions are all defined in `ecology.py` as pure functions; the choice of which to use is a parameter, not a module selection.

Goodness-of-fit comparison is a generic function in `stress/sweep.py` that accepts a list of model RHS functions and an empirical data series, and returns Bayesian model-comparison statistics. Adding a new model means writing one new RHS function; the comparison machinery is unchanged.

**`coupling.py` — the joint system.**

Pure-function specification of the coupled state-space dynamics. Tests whether the coupling produces qualitatively new behavior or merely additive effects — using the generic dynamics-classification function with the coupled and uncoupled systems as inputs.

### 2. Predictions (`src/ccaudit/predictions/`)

The predictions module is generic. There is no `prediction_1.py` through `prediction_10.py`. There is one set of functions that operates over predictions defined in `config/predictions.yaml`.

**`models.py`** defines Pydantic schemas: `Prediction`, `FalsificationCondition`, `Predicate`, `EvidenceBundle`, `ScoringResult`. Schemas only; no behavior.

**`conditions.py`** is a registry of named predicates. Each predicate is a pure function with a well-defined signature:

```python
Predicate = Callable[[EvidenceBundle, dict], PredicateResult]

PREDICATE_REGISTRY: dict[str, Predicate] = {}

def register_predicate(name: str) -> Callable[[Predicate], Predicate]:
    def decorator(fn: Predicate) -> Predicate:
        PREDICATE_REGISTRY[name] = fn
        return fn
    return decorator

@register_predicate("any_entity_quarterly_capex_reduction")
def any_entity_quarterly_capex_reduction(
    evidence: EvidenceBundle,
    parameters: dict,
) -> PredicateResult: ...
```

Predicates are pure functions over evidence and parameters. The registry is populated by decorator at import time. New predicates are added by writing one function with the decorator; no other code changes.

The decorator pattern is the one piece of mild meta-programming the codebase uses. It is functional in spirit (pure functions registered into a dict; no objects). It is the lightest possible mechanism for the dispatch logic predictions need.

**`scoring.py`** has the generic scoring function:

```python
def score_prediction(
    prediction: Prediction,
    evidence: EvidenceBundle,
    *,
    strict: bool = True,
    perturbation: float = 0.20,
) -> ScoringResult: ...
```

`strict=True` evaluates the falsification condition exactly as configured. `strict=False` runs sensitivity analysis perturbing thresholds by ±`perturbation`. A "robustly unfalsified" prediction survives both.

The scoring function reads the prediction's falsification condition from its Pydantic schema, looks up each predicate by name in the registry, and evaluates them. Composite conditions (`composite_or`, `composite_and`) are themselves predicates that recursively evaluate sub-predicates.

The output for each prediction:
1. `falsified` — is the falsification condition currently met?
2. `p_falsified_now` — given uncertainty in the data, the probability the falsification condition is currently met.
3. `p_falsified_by_window_end` — given current trends, the probability of falsification by April 2028.
4. `evidence_used` — the specific data points that supported the score.
5. `robustness` — whether the score changes under threshold perturbation.

### 3. Data ingestion (`src/ccaudit/data/`)

The data module has four files. Variation across sources lives in `config/data_sources.yaml`.

**`schema.py`** — Pydantic schemas for the data shapes the codebase consumes. `CapexRecord`, `HoldingsSnapshot`, `LicensureCount`, `FDIFlow`, `InterconnectionQueueState`, `EquityMultiple`, etc. Schemas only.

**`parsers.py`** — parser primitives. A parser is a pure function from raw bytes (or a parsed JSON/HTML/CSV intermediate) to a list of validated schema records. Different sources need different parsers; the parsers are defined here as pure functions. `data_sources.yaml` maps source IDs to parser names.

```python
@register_parser("sec_edgar_capex")
def parse_sec_edgar_capex(
    raw: bytes,
    spec: ParserSpec,
) -> list[CapexRecord]: ...

@register_parser("hkex_filing_capex")
def parse_hkex_filing_capex(
    raw: bytes,
    spec: ParserSpec,
) -> list[CapexRecord]: ...
```

Parsers are stateless. Configuration tells the ingestion function which parser to use for which source.

**`ingest.py`** — generic ingestion functions:

```python
async def fetch_source(
    source_id: str,
    config: SourceConfig,
    *,
    cache: CacheProvider,
    http: httpx.AsyncClient,
) -> RawFetchResult: ...

def parse_source(
    raw: RawFetchResult,
    config: SourceConfig,
) -> list[ValidatedRecord]: ...

async def ingest_source(
    source_id: str,
    full_config: AppConfig,
    *,
    db: duckdb.DuckDBPyConnection,
    cache: CacheProvider,
) -> IngestionResult: ...

async def ingest_all(
    full_config: AppConfig,
    *,
    db: duckdb.DuckDBPyConnection,
    cache: CacheProvider,
    filters: SourceFilter | None = None,
) -> dict[str, IngestionResult]: ...
```

The ingestion functions are async (HTTP I/O is async) but the parsing core is synchronous. Side effects (HTTP, cache, DB) are passed in as parameters; not pulled from globals.

`ingest_all` accepts a filter (e.g., "only sources tagged `equity_market`," "only sources with cadence `quarterly`," "only entities tagged `hyperscaler`") so partial ingestion is straightforward.

**`store.py`** — storage functions over DuckDB:

```python
def write_records(
    records: list[ValidatedRecord],
    table: str,
    db: duckdb.DuckDBPyConnection,
) -> WriteResult: ...

def read_series(
    series_name: str,
    filters: SeriesFilter,
    db: duckdb.DuckDBPyConnection,
) -> Polars.DataFrame: ...

def build_evidence_bundle(
    prediction: Prediction,
    db: duckdb.DuckDBPyConnection,
) -> EvidenceBundle: ...
```

The connection is passed in. The functions are pure given the connection (the DB itself is the side-effectful boundary).

**Provenance.** Every record stored carries: source ID, fetch URL, fetch timestamp, parser name, parser version, raw-content hash. The schema enforces this.

**Degraded operation.** When a source is unavailable (paywalled, rate-limited, down), `ingest_source` returns an `IngestionResult` with `status="unavailable"` and a reason. Predictions that depend on unavailable data are scored as "unscoreable" rather than against substituted data.

### 4. Adversarial-LLM critique (`src/ccaudit/adversarial/`)

**`prior_art.py`** — generic citation-graph search functions:

```python
async def fetch_citing_papers(
    paper_id: str,
    api_key: str,
    *,
    http: httpx.AsyncClient,
    limit: int = 200,
) -> list[CitingPaper]: ...

async def evaluate_priority_against_claim(
    claim: OriginalityClaim,
    paper: CitingPaper,
    llm_client: LLMClient,
) -> PriorityEvaluation: ...

async def run_prior_art_audit(
    claims: list[OriginalityClaim],
    priors: list[NamedPrior],
    *,
    llm_client: LLMClient,
    http: httpx.AsyncClient,
    api_key: str,
) -> PriorArtReport: ...
```

The audit is parameterized by the list of originality claims (loaded from config) and the list of named priors (also config). New claims and priors are added by editing YAML.

**`red_team.py`** — generic LLM-as-critic functions:

```python
async def run_critique_pass(
    pass_config: CritiquePassConfig,
    essay_text: str,
    pre_commitment_text: str,
    *,
    llm_client: LLMClient,
) -> CritiqueResult: ...

async def run_all_passes(
    pass_configs: list[CritiquePassConfig],
    essay_text: str,
    pre_commitment_text: str,
    *,
    llm_client: LLMClient,
) -> list[CritiqueResult]: ...
```

`CritiquePassConfig` is loaded from `config/critique_passes.yaml`. The prompts themselves live in `prompts/passes/` as markdown templates referenced from the config. Adding a new critique pass means editing config and writing a prompt template; the runner code is unchanged.

The runner does not aggregate critiques. Each pass produces a separate report. Aggregation hides information.

Each critique pass logs: the exact prompt used, the exact response received, token count, timestamp. This is structural — passes are reproducible to the extent the LLM is reproducible.

**`delta_audit.py`** — generic delta-checking functions:

```python
async def audit_delta(
    claim: OriginalityClaim,
    prior: NamedPrior,
    llm_client: LLMClient,
) -> DeltaAuditResult: ...

async def run_delta_audit(
    claim_prior_pairs: list[tuple[OriginalityClaim, NamedPrior]],
    *,
    llm_client: LLMClient,
) -> DeltaAuditReport: ...
```

The pairs are loaded from `config/prior_art.yaml`, which structures each named prior with the specific delta the essay claims against it. Adding a new delta to audit means editing YAML.

### 5. Stress testing (`src/ccaudit/stress/`)

Generic functions, parameterized by the apparatus to stress and the parameter space to explore.

**`sweep.py`**:

```python
def parameter_sweep(
    fn: Callable[[ParameterPoint], SweepOutcome],
    parameter_space: ParameterSpace,
    *,
    parallelism: int = 8,
) -> SweepResult: ...

def goodness_of_fit_comparison(
    candidate_models: list[Callable],
    empirical_data: pl.DataFrame,
    priors: dict[str, Prior],
) -> ModelComparisonReport: ...
```

`fn` is the apparatus function being stressed; `parameter_space` defines the sweep ranges (loaded from `apparatus_params.yaml`). Adding a new sweep means editing config; the sweep machinery is unchanged.

`goodness_of_fit_comparison` takes a list of candidate model functions and runs Bayesian comparison. The candidates are passed in as parameters — Rosenzweig-MacArthur, Goodwin, Lotka-Volterra, Arditi-Ginzburg, MacArthur consumer-resource, Wang-Hu. New candidates are added by writing one new RHS function and including it in the list.

**`sensitivity.py`** — Sobol decomposition functions, parameterized by the prediction or apparatus under analysis.

**`atlas.py`** — generic breakage-atlas generation, parameterized by the apparatus and parameter space. Output is a multi-dimensional dataset visualizable in `reporting/breakage.py`.

### 6. Reporting (`src/ccaudit/reporting/`)

**`dashboard.py`** — a Plotly-Dash app, served via `uv run ccaudit dashboard`. It pulls from the predictions registry and data store. There is no per-prediction dashboard code; the dashboard iterates over the predictions defined in config and renders each one identically. Adding a new prediction makes it appear in the dashboard automatically.

The dashboard's headline metric: count of currently-falsified predictions.

**`critique.py`** — generates the quarterly critique report by running all passes (per config), all delta audits, all prior-art evaluations, and assembling the results into a markdown report. Report structure is generic; section content is generated from data.

**`breakage.py`** — visualizes the breakage atlas. Generic visualization function operating over the atlas data.

### 7. CLI (`src/ccaudit/cli.py`)

Typer-based CLI. Each command is a thin function that loads config, calls into the appropriate library function, and renders output. No business logic in the CLI layer.

```bash
uv run ccaudit ingest [--source SOURCE_ID | --tag TAG | --all]
uv run ccaudit score [--prediction PRED_ID | --tier TIER | --all]
uv run ccaudit stress apparatus [--name {channel,ecology,coupling}] [--sweep-config PATH]
uv run ccaudit critique [--pass PASS_ID | --all]
uv run ccaudit prior-art [--claim CLAIM_ID | --all]
uv run ccaudit delta-audit [--claim CLAIM_ID | --all]
uv run ccaudit dashboard
uv run ccaudit report [--quarter YYYY-Q]
uv run ccaudit atlas [--apparatus NAME]
```

All commands accept a `--config-dir` flag (default `./config/`) so the codebase can be run against alternative configurations without code changes.

## Configuration loading

`src/ccaudit/config.py` uses Pydantic-Settings to load and validate all YAML configuration into typed Pydantic models at startup. Loading is the only place YAML is parsed; the rest of the codebase consumes typed config objects.

```python
class AppConfig(BaseModel):
    entities: list[EntityConfig]
    pension_funds: list[PensionFundConfig]
    jurisdictions: list[JurisdictionConfig]
    credentialing_bodies: list[CredentialingBodyConfig]
    grid_regions: list[GridRegionConfig]
    political_indicators: list[PoliticalIndicatorConfig]
    predictions: list[PredictionConfig]
    apparatus_params: ApparatusParamsConfig
    prior_art: PriorArtConfig
    critique_passes: list[CritiquePassConfig]
    data_sources: list[SourceConfig]

def load_config(config_dir: Path) -> AppConfig: ...
```

The function `load_config` is pure given a directory. It is called once at the entry point of each CLI command and the resulting `AppConfig` is threaded through.

## Testing requirements

- **Apparatus tests** use Hypothesis to generate random parameter combinations and verify mathematical properties: monotonicity of channel capacity in input variance, mass-conservation in the Rosenzweig system, correct Hopf detection.
- **Prediction-scoring tests** verify each registered predicate against synthetic evidence engineered to satisfy or violate it. For each predicate, at least three test cases: clearly satisfied, clearly violated, ambiguous.
- **Configuration-loading tests** verify every YAML file parses to its corresponding Pydantic model and that cross-references resolve (e.g., a prediction referencing entity `msft` succeeds because `msft` exists in `entities.yaml`).
- **Data-source tests** verify schema compliance on cached samples. Live integration tests run only with `--live`.
- **Adversarial-LLM tests** verify the structure of LLM outputs, not their substantive content.
- **Integration tests** run the full pipeline against a frozen data snapshot.

Coverage target: 80% line coverage. Critical paths (apparatus functions, prediction scoring, predicate registry) are 100%.

## Data discipline

- Every data point has provenance: source URL, fetch timestamp, parser name, parser version, content hash.
- No fabrication. Unavailable data produces `unavailable` flags, not substituted values.
- Known biases are recorded in `data_sources.yaml` and propagated through scoring.
- The essay's empirical anchors (the specific numbers from the prior-art audit) are re-verified during ingestion. Substantial drift is flagged in the critique report.

## What the codebase must produce

The codebase succeeds when it produces, on a regular cadence:

1. A live count of currently-falsified predictions, updated as data arrives.
2. A breakage atlas showing where the formal apparatuses fail.
3. A quarterly adversarial critique report (prior-art findings, red-team results, delta-audit weaknesses).
4. A Bayesian model-comparison report (Rosenzweig vs. alternatives) on empirical data.
5. A Bayesian update on each of the six original claims given current evidence.

The codebase fails — and this is the operational definition of success in this brief — when it returns clean confirmation across the board. If the codebase comes up clean, increase the aggressiveness of testing until something breaks.

## What the codebase must not do

- It must not be a backtest. Predictions are forward-looking; they score against incoming data.
- It must not silently substitute proxy data for unavailable data.
- It must not aggregate adversarial-LLM critiques into a single score.
- It must not allow users to suppress disconfirming results via configuration. The dashboard shows all predictions, period.
- It must not produce confidence intervals it cannot defend.
- **It must not bake variation into module structure.** If you find yourself writing `microsoft_capex.py`, stop. The variation belongs in YAML.
- **It must not use OOP where functions suffice.** If you find yourself writing a class with one method plus `__init__`, stop. Write a function.

## Documentation

The mkdocs site documents:

- `apparatus.md` — formal apparatuses, parameter meanings, stress-test results, breakage regimes.
- `predictions.md` — generated from `predictions.yaml`, showing each prediction with its current score.
- `critiques.md` — running log of adversarial findings, organized by claim.
- `data-sources.md` — generated from `data_sources.yaml`, showing each source with its cadence, biases, gaps.

Documentation pages that derive from configuration are *generated* from configuration, not maintained by hand. Adding a new prediction to YAML automatically adds it to the predictions documentation page.

## A specific note on the LLM critique modules

Use the most capable model available (`claude-opus-4-7` or current equivalent) for substantive critique; use a faster model (`claude-haiku-4-5-20251001` or current equivalent) for citation-graph filtering and structural pattern matching.

System prompts for each pass live in `prompts/passes/` as markdown templates. The templates use a small substitution syntax for the role, instruction, and target sections (variables come from the pass config). The runner reads template + config, performs substitution, sends the prompt, logs everything.

Each pass instructs the model to look for failures, with explicit hostile-reviewer framing. Confirmation-biased outputs are themselves a failure mode — if a pass reliably returns "the essay is excellent," the prompt is too soft and must be tightened in the config (and prompt template) without code changes.

## Final instruction

Build this codebase with the discipline of someone hired to find the essay's weaknesses, not to defend it. Treat the essay's author as the adversary. Treat clean confirmation as a failure.

Two operational checks before you mark a component done:

1. **Parameterization check.** If a reader wanted to add a new entity, country, prediction, or critique pass, would they need to write Python? If yes, the parameterization is wrong and you've baked variation into structure. Move it to config.
2. **Functional check.** Does this component use a class? If yes, can the class be replaced by a module of pure functions? In nearly every case, yes. Replace it. The exceptions (Pydantic models, Protocols, frozen dataclasses, context managers, CLI command groups) are explicit and narrow.

When in doubt about whether to add a test, add it. When in doubt about whether a falsification condition is too lenient, tighten it within the bounds of what the essay actually states. When in doubt about whether to write a class or a function, write the function.

The deliverable is a codebase whose existence makes the essay harder to defend, not easier. If the essay survives this codebase intact, the survival is informative. If the essay does not survive, the failure is more informative.
