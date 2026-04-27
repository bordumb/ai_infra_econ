# ccaudit task runner.  `just` lists targets;  `just run` runs the full sim.
set shell := ["bash", "-cu"]

CONFIG_DIR := "config"
DB_PATH := "data/ccaudit.duckdb"
ARTIFACTS := "artifacts"

# Default — print available recipes.
default:
    @just --list

# Install dependencies via uv.
sync:
    uv sync --extra dev

# One-shot: every wired feature, with per-step timing + auto-prune history.
run: sync
    mkdir -p {{ARTIFACTS}} data
    uv run ccaudit pipeline --config-dir {{CONFIG_DIR}} --db-path {{DB_PATH}} --artifacts-dir {{ARTIFACTS}}
    @echo "→ wrote {{ARTIFACTS}}/quarterly_report.md (timings: {{ARTIFACTS}}/timings.json)"

# Diff last two history snapshots.
diff:
    uv run ccaudit diff --artifacts-dir {{ARTIFACTS}}

# List historical runs.
history-list:
    uv run ccaudit history list

# Prune to most recent N runs (default 20).
history-prune keep_n="20":
    uv run ccaudit history prune --keep-n {{keep_n}}

# Free sources only (no API keys / no manual seeds needed).
run-free: sync
    mkdir -p {{ARTIFACTS}} data
    uv run ccaudit check-config --config-dir {{CONFIG_DIR}}
    -uv run ccaudit ingest --tier free --config-dir {{CONFIG_DIR}} --db-path {{DB_PATH}} --artifacts-dir {{ARTIFACTS}}
    uv run ccaudit score --config-dir {{CONFIG_DIR}} --db-path {{DB_PATH}}

# Free + keyed sources (requires ANTHROPIC_API_KEY for LLM; OpenAlex needs
# no key — prior-art works keyless, OPENALEX_MAILTO only routes politely).
run-keyed: sync
    @[ -n "$ANTHROPIC_API_KEY" ] || echo "warn: ANTHROPIC_API_KEY not set — LLM critiques will use fake LLM"
    just run

# Adds paid sources (Pitchbook); errors if PITCHBOOK_API_KEY missing AND --strict-paid set.
run-paid: sync
    @[ -n "$PITCHBOOK_API_KEY" ] || (echo "warn: PITCHBOOK_API_KEY not set — paid sources will be skipped" && exit 0)
    -uv run ccaudit ingest --tier paid --config-dir {{CONFIG_DIR}} --db-path {{DB_PATH}} --artifacts-dir {{ARTIFACTS}}
    just run

# Live LLM critique — same as `just run` now (auto-detects key); kept as alias.
run-live: sync
    just run

# Cross-model critique replication (requires OPENAI_API_KEY and/or GOOGLE_API_KEY).
run-cross-model: sync
    just run
    uv run ccaudit critique --cross-model --accept-cost --config-dir {{CONFIG_DIR}} --out {{ARTIFACTS}}/critiques

# Force fake LLM (CI / testing without burning API tokens).
run-fake: sync
    mkdir -p {{ARTIFACTS}} data
    uv run ccaudit pipeline --fake-llm --config-dir {{CONFIG_DIR}} --db-path {{DB_PATH}} --artifacts-dir {{ARTIFACTS}}

# Manual-seed status report.
seed-status:
    uv run ccaudit seed status --config-dir {{CONFIG_DIR}}

# Aggressiveness ratchet: propose tightened thresholds (does NOT apply).
run-aggressiveness-ratchet: sync
    uv run ccaudit score --config-dir {{CONFIG_DIR}} --db-path {{DB_PATH}}
    uv run ccaudit ratchet propose --config-dir {{CONFIG_DIR}} --db-path {{DB_PATH}} --out {{ARTIFACTS}}/proposed_thresholds.yaml
    @echo "Review {{ARTIFACTS}}/proposed_thresholds.yaml then run: uv run ccaudit ratchet apply"

# Full check loop.
check:
    uv run ruff check src tests
    uv run mypy src
    uv run pytest -q

test:
    uv run pytest -q

lint:
    uv run ruff check src tests
    uv run ruff format --check src tests

format:
    uv run ruff format src tests

dashboard:
    uv run ccaudit dashboard --config-dir {{CONFIG_DIR}} --db-path {{DB_PATH}}

clean:
    rm -rf {{ARTIFACTS}} {{DB_PATH}} {{DB_PATH}}.wal .pytest_cache .mypy_cache .ruff_cache .hypothesis
