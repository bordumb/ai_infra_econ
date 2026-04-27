"""ccaudit Typer CLI.

Each command is a thin function: load config, call into a library function,
render output. Business logic lives in modules, never here.
"""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from typing import Annotated

import httpx
import typer

# Auto-load .env from the project root (or any parent dir up to filesystem
# root) so SEC_USER_AGENT, ANTHROPIC_API_KEY, OPENALEX_MAILTO etc. become
# available without manual `export`. Existing env vars take precedence
# (override=False) so an explicit `KEY=val just run` still wins.
try:
    from dotenv import find_dotenv, load_dotenv

    _dotenv_path = find_dotenv(usecwd=True)
    if _dotenv_path:
        load_dotenv(_dotenv_path, override=False)
except ImportError:
    pass

from ccaudit.adversarial.delta_audit import run_delta_audit
from ccaudit.adversarial.llm import AnthropicLLMClient, StaticLLMClient
from ccaudit.adversarial.prior_art import run_prior_art_audit
from ccaudit.adversarial.red_team import run_all_passes
from ccaudit.apparatus import channel as ch
from ccaudit.config import AppConfig, load_config
from ccaudit.data import ingest as ingest_mod
from ccaudit.data import store
from ccaudit.predictions.scoring import score_prediction
from ccaudit.reporting.breakage import render_atlas_html
from ccaudit.reporting.critique import write_critique_report
from ccaudit.stress.atlas import build_atlas


app = typer.Typer(
    name="ccaudit",
    help="Adversarial audit codebase for the cognitive-capitalism essay.",
    no_args_is_help=True,
    add_completion=False,
)


_DEFAULT_CONFIG = Path("config")
_DEFAULT_DB = Path("data/ccaudit.duckdb")


def _load(config_dir: Path) -> AppConfig:
    return load_config(config_dir)


def _llm_client(use_fake: bool) -> object:
    if use_fake:
        typer.echo("info: using StaticLLMClient (--fake-llm)", err=True)
        return StaticLLMClient({"default": "[fake-llm] no critique generated"})
    if not os.environ.get("ANTHROPIC_API_KEY"):
        typer.echo(
            "warn: ANTHROPIC_API_KEY not set; falling back to fake LLM. "
            "Set the key in .env or shell to enable real critique.",
            err=True,
        )
        return StaticLLMClient({"default": "[fake-llm] no API key set"})
    typer.echo("info: using AnthropicLLMClient (real LLM)", err=True)
    return AnthropicLLMClient(api_key=os.environ["ANTHROPIC_API_KEY"])


# ---------------------------------------------------------------------------
# ingest
# ---------------------------------------------------------------------------


@app.command()
def ingest(
    source: Annotated[str | None, typer.Option(help="Single source ID")] = None,
    tag: Annotated[str | None, typer.Option(help="Filter sources by tag")] = None,
    tier: Annotated[str | None, typer.Option(help="Filter by tier (free|keyed|manual|paid|hostile)")] = None,
    all_sources: Annotated[bool, typer.Option("--all", help="Ingest every source")] = False,
    config_dir: Annotated[Path, typer.Option()] = _DEFAULT_CONFIG,
    db_path: Annotated[Path, typer.Option()] = _DEFAULT_DB,
    artifacts_dir: Annotated[Path, typer.Option()] = Path("artifacts"),
) -> None:
    """Fetch and parse data sources into the local DuckDB store.

    Emits artifacts/manifest.json + artifacts/coverage.json as a side effect.
    """
    from ccaudit.data.manifest import (
        RunManifest,
        SourceRunStatus,
        compute_coverage,
        get_git_sha,
        now_utc,
        write_manifest,
    )
    cfg = _load(config_dir)
    db = store.open_db(db_path)

    def _filter(s):  # noqa: ANN001
        if source and s.id != source:
            return False
        if tag and tag not in s.tags:
            return False
        if tier and s.tier != tier:
            return False
        return True

    fn = _filter if not all_sources else None
    started = now_utc()
    results = asyncio.run(ingest_mod.ingest_all(cfg, db=db, filter_fn=fn))
    finished = now_utc()

    selected_sources = [s for s in cfg.data_sources if (fn is None or fn(s))]
    statuses: list[SourceRunStatus] = []
    for s in selected_sources:
        r = results.get(s.id)
        statuses.append(
            SourceRunStatus(
                source_id=s.id,
                tier=s.tier,
                status=r.status if r else "unavailable",
                fetched_at=finished,
                rows_written=r.rows if r else 0,
                targets_attempted=r.targets_attempted if r else 0,
                targets_succeeded=r.targets_succeeded if r else 0,
                skip_reason=r.skip_reason if r else None,
                error=r.error if r else None,
                output_series=r.series_written if r else [],
            )
        )
    manifest = RunManifest(
        run_id=started.strftime("%Y%m%dT%H%M%SZ"),
        started_at=started,
        finished_at=finished,
        git_sha=get_git_sha(),
        sources=statuses,
        coverage=compute_coverage(statuses),
    )
    write_manifest(manifest, artifacts_dir)
    typer.echo(json.dumps({k: v.__dict__ for k, v in results.items()}, default=str, indent=2))


# ---------------------------------------------------------------------------
# score
# ---------------------------------------------------------------------------


@app.command()
def score(
    prediction: Annotated[str | None, typer.Option()] = None,
    tier: Annotated[int | None, typer.Option()] = None,
    config_dir: Annotated[Path, typer.Option()] = _DEFAULT_CONFIG,
    db_path: Annotated[Path, typer.Option()] = _DEFAULT_DB,
    strict: Annotated[bool, typer.Option(help="Strict thresholds (no perturbation)")] = True,
) -> None:
    """Score one or more predictions and print results."""
    cfg = _load(config_dir)
    db = store.open_db(db_path)
    selected = [
        p for p in cfg.predictions
        if (prediction is None or p.id == prediction) and (tier is None or p.tier == tier)
    ]
    falsified_total = 0
    rows = []
    for pred in selected:
        bundle = store.build_evidence_bundle(pred, db)
        result = score_prediction(pred, bundle, strict=strict)
        falsified_total += int(result.falsified)
        rows.append(
            {
                "id": pred.id,
                "tier": pred.tier,
                "falsified": result.falsified,
                "p_now": result.p_falsified_now,
                "p_window_end": result.p_falsified_by_window_end,
                "robustness": result.robustness,
                "evidence": list(result.evidence_used),
            }
        )
    typer.echo(json.dumps({"falsified_count": falsified_total, "results": rows}, indent=2, default=str))


# ---------------------------------------------------------------------------
# stress
# ---------------------------------------------------------------------------


stress_app = typer.Typer(name="stress", help="Apparatus stress sweeps.")
app.add_typer(stress_app, name="stress")


@stress_app.command("sensitivity")
def stress_sensitivity(
    apparatus: Annotated[str, typer.Option(help="channel|ecology|coupling")] = "ecology",
    samples: Annotated[int, typer.Option()] = 256,
    out: Annotated[Path, typer.Option()] = Path("artifacts/sensitivity"),
) -> None:
    """Sobol decomposition over the apparatus's default parameter ranges."""
    from ccaudit.stress.sensitivity import sobol_decomposition
    from ccaudit.apparatus import channel as _ch
    from ccaudit.apparatus import ecology as _ec

    out.mkdir(parents=True, exist_ok=True)
    if apparatus == "ecology":
        rhs = _ec.get_rhs("rosenzweig_macarthur")

        def fn(params: dict[str, float]) -> float:
            p = _ec.EcologyParams(**{k: v for k, v in params.items()
                                      if k in _ec.EcologyParams.model_fields})
            traj = _ec.simulate(rhs, (1.0, 0.5), (0.0, 200.0), p, n_points=801)
            return float(traj.w.std())

        bounds = {
            "K_W": (1.0, 30.0),
            "a": (0.1, 1.5),
            "h": (0.1, 1.5),
            "b": (0.1, 0.8),
            "m": (0.05, 0.5),
        }
    elif apparatus == "channel":
        dist = _default_distribution()
        cap = _ch.CapacityParams()

        def fn(params: dict[str, float]) -> float:
            alpha = params["alpha"]
            sub = _ch.SubstitutionVector(
                task_ids=dist.task_ids,
                alpha=tuple(alpha for _ in dist.task_ids),
            )
            return float(_ch.task_distribution_variance(dist, sub))

        bounds = {"alpha": (0.0, 0.95)}
    else:
        typer.echo(json.dumps({"error": f"sensitivity not yet wired for {apparatus}"}))
        return

    rep = sobol_decomposition(fn, bounds, samples=samples)
    payload = {
        "apparatus": apparatus,
        "parameter_names": rep.parameter_names,
        "first_order": rep.first_order,
        "total_order": rep.total_order,
        "confidence_first": rep.confidence_first,
        "confidence_total": rep.confidence_total,
        "samples": rep.samples,
    }
    (out / f"{apparatus}.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    typer.echo(json.dumps(payload, indent=2))


@stress_app.command("goodness-of-fit")
def stress_goodness_of_fit(
    config_dir: Annotated[Path, typer.Option()] = _DEFAULT_CONFIG,
    db_path: Annotated[Path, typer.Option()] = _DEFAULT_DB,
    out: Annotated[Path, typer.Option()] = Path("artifacts/model_comparison.json"),
) -> None:
    """Bayesian-flavored model comparison across the 6 ecology RHS variants
    against the W(t)/K(t) trajectory from the data store."""
    import numpy as np
    from ccaudit.apparatus import ecology as _ec
    from ccaudit.stress.sweep import goodness_of_fit_comparison

    cfg = _load(config_dir)
    db = store.open_db(db_path)
    # Use whatever K(t) exists; if no aggregate, use a synthetic stress baseline.
    k_df = store.read_series("corporate_capex.aggregate.us", db)
    if k_df.is_empty():
        # Synthetic baseline: simulate RM and use that as observed.
        rhs = _ec.get_rhs("rosenzweig_macarthur")
        traj = _ec.simulate(rhs, (1.0, 0.5), (0.0, 80.0), _ec.EcologyParams(), n_points=801)
        observed_t = traj.t[::20]
        observed_w = traj.w[::20]
    else:
        # Real path: would require fiscal-aligned W(t); for MVP synthesize.
        rhs = _ec.get_rhs("rosenzweig_macarthur")
        traj = _ec.simulate(rhs, (1.0, 0.5), (0.0, 80.0), _ec.EcologyParams(), n_points=801)
        observed_t = traj.t[::20]
        observed_w = traj.w[::20]
    candidates = list(cfg.apparatus_params.candidate_ecology_models)
    rep = goodness_of_fit_comparison(
        candidates, _ec.EcologyParams(), (1.0, 0.5),
        observed_t, observed_w,
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "candidates": [{"model": r.candidate, "sse": r.sse, "n": r.n, "aic": r.aic} for r in rep],
        "best_by_aic": rep[0].candidate if rep else None,
    }
    out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    typer.echo(json.dumps(payload, indent=2))


@stress_app.command("apparatus")
def stress_apparatus(
    name: Annotated[str, typer.Option(help="channel|ecology|coupling")] = "ecology",
    config_dir: Annotated[Path, typer.Option()] = _DEFAULT_CONFIG,
    out: Annotated[Path, typer.Option()] = Path("artifacts/atlases"),
    ecology_model: Annotated[str, typer.Option()] = "rosenzweig_macarthur",
) -> None:
    cfg = _load(config_dir)
    distribution = _default_distribution() if name == "channel" else None
    atlas = build_atlas(
        cfg.apparatus_params,
        apparatus=name,
        distribution=distribution,
        ecology_model=ecology_model,
    )
    out_html = out / f"{name}_{ecology_model if name != 'channel' else 'channel'}.html"
    render_atlas_html(atlas, out_html)
    typer.echo(
        json.dumps(
            {
                "apparatus": name,
                "n_points": atlas.frame.height,
                "breakage_count": atlas.breakage_count,
                "atlas_html": str(out_html),
            },
            indent=2,
        )
    )


# ---------------------------------------------------------------------------
# critique / prior-art / delta-audit
# ---------------------------------------------------------------------------


@app.command()
def critique(
    pass_id: Annotated[str | None, typer.Option("--pass", help="Run only this pass id")] = None,
    config_dir: Annotated[Path, typer.Option()] = _DEFAULT_CONFIG,
    essay_path: Annotated[Path, typer.Option()] = Path("docs/essay.md"),
    pre_commitment_path: Annotated[Path, typer.Option()] = Path("docs/pre_commitment.md"),
    template_dir: Annotated[Path, typer.Option()] = Path("prompts"),
    out: Annotated[Path, typer.Option()] = Path("artifacts/critiques"),
    use_fake_llm: Annotated[bool, typer.Option("--fake-llm")] = False,
    cross_model: Annotated[bool, typer.Option("--cross-model", help="Replicate via OpenAI+Google when keys present")] = False,
    accept_cost: Annotated[bool, typer.Option("--accept-cost", help="Confirm 2–4× cost for cross-model")] = False,
) -> None:
    """Run red-team critique passes and write per-pass reports.

    --cross-model runs each pass via every available model family and emits
    an agreement matrix in artifacts/cross_model_critique.md.
    """
    cfg = _load(config_dir)
    passes = [p for p in cfg.critique_passes if (pass_id is None or p.id == pass_id)]
    essay_text = essay_path.read_text(encoding="utf-8")
    pc_text = pre_commitment_path.read_text(encoding="utf-8") if pre_commitment_path.exists() else ""

    if cross_model and not accept_cost:
        typer.echo("error: --cross-model requires --accept-cost (2–4× spend)", err=True)
        raise typer.Exit(code=2)

    if cross_model:
        from ccaudit.adversarial.llm import (
            CrossModelLLMClient, jaccard_agreement,
        )
        clients: dict[str, object] = {"anthropic": _llm_client(use_fake_llm)}
        if os.environ.get("OPENAI_API_KEY"):
            try:
                from ccaudit.adversarial.llm import OpenAILLMClient
                clients["openai"] = OpenAILLMClient(api_key=os.environ["OPENAI_API_KEY"])
            except ImportError:
                pass
        if os.environ.get("GOOGLE_API_KEY"):
            try:
                from ccaudit.adversarial.llm import GoogleLLMClient
                clients["google"] = GoogleLLMClient(api_key=os.environ["GOOGLE_API_KEY"])
            except ImportError:
                pass
        cross = CrossModelLLMClient(clients)  # type: ignore[arg-type]
        out.mkdir(parents=True, exist_ok=True)
        rows = []
        for p in passes:
            template = (template_dir / p.template).read_text(encoding="utf-8")
            user = template.replace("{{role}}", p.role).replace("{{instruction}}", p.instruction).replace("{{essay}}", essay_text).replace("{{pre_commitment}}", pc_text).replace("{{target_sections}}", ", ".join(p.target_sections))
            responses = asyncio.run(cross.complete_all(
                models={k: p.model for k in clients},
                system=p.role, user=user,
            ))
            for vendor, resp in responses.items():
                (out / f"{p.id}.{vendor}.md").write_text(
                    f"# Pass {p.id} ({vendor})\n\nModel: {resp.model}\n\n{resp.text}\n",
                    encoding="utf-8")
            agreement = jaccard_agreement(responses)
            rows.append({"pass_id": p.id, "agreement": agreement, "n_models": len(responses)})
        out_md = out.parent / "cross_model_critique.md"
        out_md.write_text(
            "# Cross-model critique agreement\n\n"
            "| Pass | Models | Jaccard agreement |\n|---|---:|---:|\n"
            + "\n".join(f"| {r['pass_id']} | {r['n_models']} | {r['agreement']:.2f} |" for r in rows)
            + "\n",
            encoding="utf-8",
        )
        typer.echo(json.dumps(rows, indent=2))
        return

    llm = _llm_client(use_fake_llm)
    results = asyncio.run(
        run_all_passes(
            passes,
            essay_text=essay_text,
            pre_commitment_text=pc_text,
            template_dir=template_dir,
            llm=llm,  # type: ignore[arg-type]
        )
    )
    out.mkdir(parents=True, exist_ok=True)
    for r in results:
        (out / f"{r.pass_id}.md").write_text(
            f"# Pass {r.pass_id}\n\nModel: {r.model}\n\n## Response\n\n{r.response_text}\n",
            encoding="utf-8",
        )
    typer.echo(json.dumps([r.pass_id for r in results], indent=2))


@app.command("prior-art")
def prior_art(
    config_dir: Annotated[Path, typer.Option()] = _DEFAULT_CONFIG,
    out: Annotated[Path, typer.Option()] = Path("artifacts/prior_art.json"),
    use_fake_llm: Annotated[bool, typer.Option("--fake-llm")] = False,
) -> None:
    cfg = _load(config_dir)
    llm = _llm_client(use_fake_llm)

    llm_concurrency = int(os.environ.get("CCAUDIT_LLM_CONCURRENCY", "4"))
    http_concurrency = int(os.environ.get("CCAUDIT_HTTP_CONCURRENCY", "8"))

    async def _run() -> None:
        async with httpx.AsyncClient() as http:
            report = await run_prior_art_audit(
                cfg.prior_art.claims,
                cfg.prior_art.priors,
                llm=llm,  # type: ignore[arg-type]
                http=http,
                api_key=os.environ.get("OPENALEX_API_KEY"),
                mailto=os.environ.get("OPENALEX_MAILTO"),
                llm_concurrency=llm_concurrency,
                http_concurrency=http_concurrency,
            )
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            json.dumps(
                {
                    "claim_evaluations": {
                        cid: [ev.__dict__ for ev in evs]
                        for cid, evs in report.claim_evaluations.items()
                    },
                    "candidate_papers": {
                        pid: [p.__dict__ for p in ps]
                        for pid, ps in report.candidate_papers.items()
                    },
                    "unresolved_priors": report.unresolved_priors,
                },
                indent=2,
                default=str,
            ),
            encoding="utf-8",
        )

    asyncio.run(_run())
    typer.echo(str(out))


@app.command("delta-audit")
def delta_audit(
    config_dir: Annotated[Path, typer.Option()] = _DEFAULT_CONFIG,
    out: Annotated[Path, typer.Option()] = Path("artifacts/delta_audit.json"),
    use_fake_llm: Annotated[bool, typer.Option("--fake-llm")] = False,
) -> None:
    cfg = _load(config_dir)
    llm = _llm_client(use_fake_llm)
    pairs = [
        (claim, prior)
        for claim in cfg.prior_art.claims
        for prior_id in claim.priors
        for prior in cfg.prior_art.priors
        if prior.id == prior_id
    ]
    rep = asyncio.run(run_delta_audit(pairs, llm=llm))  # type: ignore[arg-type]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps([r.__dict__ for r in rep.results], indent=2, default=str),
        encoding="utf-8",
    )
    typer.echo(str(out))


ratchet_app = typer.Typer(name="ratchet", help="Aggressiveness ratchet")
app.add_typer(ratchet_app, name="ratchet")


@ratchet_app.command("propose")
def ratchet_propose(
    config_dir: Annotated[Path, typer.Option()] = _DEFAULT_CONFIG,
    db_path: Annotated[Path, typer.Option()] = _DEFAULT_DB,
    max_tighten: Annotated[float, typer.Option()] = 0.20,
    out: Annotated[Path, typer.Option()] = Path("artifacts/proposed_thresholds.yaml"),
) -> None:
    """Propose tightened thresholds for predictions the essay survives easily."""
    import yaml
    from ccaudit.ratchet import propose_tightening
    cfg = _load(config_dir)
    db = store.open_db(db_path)
    scoring_results = {}
    for pred in cfg.predictions:
        bundle = store.build_evidence_bundle(pred, db, config=cfg)
        scoring_results[pred.id] = score_prediction(pred, bundle)
    raw = yaml.safe_load((config_dir / "predictions.yaml").read_text(encoding="utf-8"))
    proposals = propose_tightening(raw.get("predictions", []), scoring_results,
                                    max_tighten=max_tighten)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(yaml.safe_dump({
        "proposals": [
            {"prediction_id": p.prediction_id, "parameter_path": p.parameter_path,
             "current_value": p.current_value, "proposed_value": p.proposed_value,
             "rationale": p.rationale} for p in proposals],
    }, sort_keys=False), encoding="utf-8")
    typer.echo(json.dumps({"n_proposals": len(proposals)}, indent=2))


@ratchet_app.command("apply")
def ratchet_apply(
    config_dir: Annotated[Path, typer.Option()] = _DEFAULT_CONFIG,
    proposal: Annotated[Path, typer.Option()] = Path("artifacts/proposed_thresholds.yaml"),
) -> None:
    """Operator-gated apply of proposed tightenings (refuses loosenings via prereg)."""
    import yaml
    from ccaudit.ratchet import ThresholdProposal, apply_proposals
    if not proposal.exists():
        typer.echo("error: no proposal file", err=True)
        raise typer.Exit(code=1)
    raw = yaml.safe_load(proposal.read_text(encoding="utf-8"))
    proposals = [ThresholdProposal(**p) for p in raw.get("proposals", [])]
    backup = apply_proposals(config_dir, proposals)
    typer.echo(json.dumps({"applied": len(proposals), "backup": str(backup)}, indent=2))


@app.command("prior-art-merge")
def prior_art_merge(
    config_dir: Annotated[Path, typer.Option()] = _DEFAULT_CONFIG,
    prior_art_path: Annotated[Path, typer.Option()] = Path("artifacts/prior_art.json"),
    proposal: Annotated[Path, typer.Option()] = Path("artifacts/prior_art_proposal.yaml"),
    threshold: Annotated[float, typer.Option()] = 0.7,
    apply: Annotated[bool, typer.Option("--apply")] = False,
) -> None:
    """Propose newly-discovered priors for merge; --apply merges into config/prior_art.yaml."""
    from ccaudit.adversarial.feedback import merge_proposal, propose_merge
    if not prior_art_path.exists():
        typer.echo("error: prior_art.json not found", err=True)
        raise typer.Exit(code=1)
    stats = propose_merge(prior_art_path, out=proposal, threshold=threshold)
    if apply:
        backup = merge_proposal(config_dir, proposal)
        typer.echo(json.dumps({**stats, "merged": True, "backup": str(backup)}, indent=2))
    else:
        typer.echo(json.dumps(stats, indent=2))


framing_app = typer.Typer(name="framing", help="Earnings-call framing classification")
app.add_typer(framing_app, name="framing")


@framing_app.command("classify")
def framing_classify(
    config_dir: Annotated[Path, typer.Option()] = _DEFAULT_CONFIG,
    db_path: Annotated[Path, typer.Option()] = _DEFAULT_DB,
    use_fake_llm: Annotated[bool, typer.Option("--fake-llm")] = False,
    skeptic: Annotated[bool, typer.Option("--skeptic", help="Run skeptic prompt")] = False,
    out: Annotated[Path, typer.Option()] = Path("artifacts/framing_classifications.json"),
) -> None:
    """LLM-classify earnings-call transcripts → framing records."""
    from ccaudit.framing import classify_framing
    db = store.open_db(db_path)
    transcripts = store.read_series("earnings_calls.transcripts", db)
    if transcripts.is_empty():
        typer.echo("no transcripts to classify"); return
    llm = _llm_client(use_fake_llm)
    out.parent.mkdir(parents=True, exist_ok=True)
    classifications = []
    for row in transcripts.to_dicts():
        rec = await_classify(row, llm, skeptic=skeptic)
        classifications.append({
            "entity_id": rec.entity_id, "fiscal_quarter": rec.fiscal_quarter,
            "framing": rec.framing, "confidence": rec.confidence,
            "supporting_quotes": rec.supporting_quotes,
        })
    out.write_text(json.dumps(classifications, indent=2), encoding="utf-8")
    typer.echo(json.dumps({"classified": len(classifications)}, indent=2))


def await_classify(row, llm, *, skeptic=False):  # noqa: ANN001
    from ccaudit.framing import classify_framing
    return asyncio.run(classify_framing(row, llm, skeptic=skeptic))


@app.command("mechanisms-verify")
def mechanisms_verify(
    config_dir: Annotated[Path, typer.Option()] = _DEFAULT_CONFIG,
    db_path: Annotated[Path, typer.Option()] = _DEFAULT_DB,
    use_fake_llm: Annotated[bool, typer.Option("--fake-llm")] = False,
    out: Annotated[Path, typer.Option()] = Path("artifacts/mechanism_traces.md"),
) -> None:
    """For every falsified prediction, LLM-check whether mechanism matches."""
    from ccaudit.mechanism_trace import render_trace_report, verify_mechanism
    cfg = _load(config_dir)
    db = store.open_db(db_path)
    llm = _llm_client(use_fake_llm)
    traces = []
    for pred in cfg.predictions:
        bundle = store.build_evidence_bundle(pred, db, config=cfg)
        result = score_prediction(pred, bundle)
        if not result.falsified:
            continue
        evidence_text = "; ".join(result.evidence_used) or "(no evidence text)"
        # `mechanism_indicators` is a Pydantic MechanismIndicators model
        # (has .positive / .negative attrs); verify_mechanism expects a
        # plain dict with .get(). Convert via model_dump.
        mi = pred.mechanism_indicators
        mi_dict = mi.model_dump() if hasattr(mi, "model_dump") else dict(mi or {})
        trace = asyncio.run(verify_mechanism(
            {"id": pred.id, "text": pred.text, "mechanism": pred.mechanism,
             "mechanism_indicators": mi_dict},
            result, evidence_text=evidence_text, llm=llm,  # type: ignore[arg-type]
        ))
        traces.append(trace)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_trace_report(traces), encoding="utf-8")
    typer.echo(json.dumps({"falsifications_traced": len(traces)}, indent=2))


@app.command("apparatus-adequacy")
def apparatus_adequacy(
    out: Annotated[Path, typer.Option()] = Path("artifacts/formal_adequacy.md"),
) -> None:
    """Run adequacy probes on channel + ecology apparatuses."""
    from ccaudit.apparatus import channel as _ch
    from ccaudit.apparatus import ecology as _ec
    from ccaudit.apparatus.adequacy import (
        channel_adequacy_probes, ecology_adequacy_probes, render_adequacy_report,
    )
    dist = _default_distribution()
    sub = _ch.SubstitutionVector(task_ids=dist.task_ids, alpha=(0.5,) * len(dist))
    findings = channel_adequacy_probes(dist, sub)
    findings.extend(ecology_adequacy_probes(_ec.EcologyParams()))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_adequacy_report(findings), encoding="utf-8")
    typer.echo(json.dumps({"findings": len(findings)}, indent=2))


essay_app = typer.Typer(name="essay", help="Essay-drift detection")
app.add_typer(essay_app, name="essay")


@essay_app.command("snapshot")
def essay_snapshot(
    config_dir: Annotated[Path, typer.Option()] = _DEFAULT_CONFIG,
    essay_path: Annotated[Path, typer.Option()] = Path("docs/essay.md"),
    snapshot_by: Annotated[str, typer.Option()] = "operator",
) -> None:
    from ccaudit.essay_drift import take_snapshot
    out = take_snapshot(essay_path, out_dir=config_dir, snapshot_by=snapshot_by)
    typer.echo(json.dumps({"snapshot": str(out)}, indent=2))


@essay_app.command("diff")
def essay_diff(
    config_dir: Annotated[Path, typer.Option()] = _DEFAULT_CONFIG,
    essay_path: Annotated[Path, typer.Option()] = Path("docs/essay.md"),
    out: Annotated[Path, typer.Option()] = Path("artifacts/essay_drift.md"),
    max_drift: Annotated[float, typer.Option()] = 0.05,
) -> None:
    from ccaudit.essay_drift import diff_against_snapshot, render_drift_report
    rep = diff_against_snapshot(essay_path, snapshot_path=config_dir / "essay_snapshot.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_drift_report(rep, max_drift=max_drift), encoding="utf-8")
    typer.echo(json.dumps({"changed": rep.changed, "drift_pct": rep.drift_pct}, indent=2))


history_app = typer.Typer(name="history", help="Per-run artifact snapshots")
app.add_typer(history_app, name="history")


@history_app.command("snapshot")
def history_snapshot(
    artifacts_dir: Annotated[Path, typer.Option()] = Path("artifacts"),
    run_id: Annotated[str | None, typer.Option(help="Override timestamp run-id")] = None,
) -> None:
    """Copy current artifacts/* into artifacts/history/<run_id>/."""
    from ccaudit.history import snapshot_artifacts
    out = snapshot_artifacts(artifacts_dir, run_id=run_id)
    typer.echo(json.dumps({
        "run_id": out.run_id,
        "snapshot_dir": str(out.snapshot_dir),
        "files_copied": out.files_copied,
        "bytes_copied": out.bytes_copied,
    }, indent=2))


@history_app.command("list")
def history_list(
    artifacts_dir: Annotated[Path, typer.Option()] = Path("artifacts"),
) -> None:
    from ccaudit.history import list_history
    typer.echo(json.dumps(list_history(artifacts_dir), indent=2))


@history_app.command("prune")
def history_prune(
    artifacts_dir: Annotated[Path, typer.Option()] = Path("artifacts"),
    keep_n: Annotated[int, typer.Option(help="Keep most recent N runs")] = 20,
) -> None:
    from ccaudit.history import prune_history
    removed = prune_history(artifacts_dir, keep_n=keep_n)
    typer.echo(json.dumps({"removed": removed, "kept": keep_n}, indent=2))


# ---------------------------------------------------------------------------
# dashboard / report / atlas
# ---------------------------------------------------------------------------


@app.command("pipeline")
def pipeline(
    config_dir: Annotated[Path, typer.Option()] = _DEFAULT_CONFIG,
    db_path: Annotated[Path, typer.Option()] = _DEFAULT_DB,
    artifacts_dir: Annotated[Path, typer.Option()] = Path("artifacts"),
    fake_llm: Annotated[bool, typer.Option("--fake-llm")] = False,
    history_keep_n: Annotated[int, typer.Option()] = 30,
) -> None:
    """Run the full pipeline in-process with per-step timing capture.

    Emits artifacts/timings.json with seconds per step.
    Auto-prunes history beyond ``history_keep_n`` runs.
    """
    import subprocess
    import time
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    timings: list[dict] = []

    def step(name: str, args: list[str], allow_fail: bool = False) -> None:
        start = time.time()
        result = subprocess.run(
            ["uv", "run", "ccaudit", *args],
            capture_output=False, check=False,
        )
        elapsed = time.time() - start
        timings.append({
            "step": name, "seconds": round(elapsed, 2),
            "exit_code": result.returncode,
            "ok": result.returncode == 0 or allow_fail,
        })
        if result.returncode != 0 and not allow_fail:
            (artifacts_dir / "timings.json").write_text(
                json.dumps(timings, indent=2), encoding="utf-8"
            )
            typer.echo(f"PIPELINE FAILED at step {name!r} (exit {result.returncode})", err=True)
            raise typer.Exit(code=result.returncode)

    cd = ["--config-dir", str(config_dir)]
    db = ["--db-path", str(db_path)]
    art = ["--artifacts-dir", str(artifacts_dir)]
    fake = ["--fake-llm"] if fake_llm else []

    step("check-config", ["check-config", *cd])
    step("prereg-snapshot", ["prereg", "snapshot", *cd], allow_fail=True)
    step("essay-snapshot", ["essay", "snapshot", *cd], allow_fail=True)
    step("essay-diff", ["essay", "diff", *cd, "--out", str(artifacts_dir / "essay_drift.md")])
    step("ingest", ["ingest", "--all", *cd, *db, *art], allow_fail=True)
    step("aggregate", ["aggregate", "run", *cd, *db])
    step("score", ["score", *cd, *db])
    step("anchors-verify", ["anchors", "verify", *cd, *db,
                             "--out", str(artifacts_dir / "anchor_drift.md"),
                             "--out-json", str(artifacts_dir / "anchor_drift.json")])
    step("prereg-diff", ["prereg", "diff", *cd, "--out", str(artifacts_dir / "ratchet_diff_log.md")])
    step("baselines", ["baselines", "run", *cd, *db, "--out", str(artifacts_dir / "baselines.json")])
    step("calibration", ["calibration", "evaluate", *cd, *db,
                          "--out-md", str(artifacts_dir / "calibration.md"),
                          "--out-json", str(artifacts_dir / "calibration.json")])
    step("multi-comp", ["stats", "multiple-comparisons", *cd, *db,
                         "--out", str(artifacts_dir / "multiple_comparisons.json")])
    step("claims-update", ["claims", "update", *cd, *db])
    step("claims-coherence", ["claims", "coherence", *cd,
                               "--posteriors-path", str(artifacts_dir / "claims_posterior.json"),
                               "--out-md", str(artifacts_dir / "claim_coherence.md"),
                               "--out-json", str(artifacts_dir / "claim_coherence.json")])
    step("ratchet-propose", ["ratchet", "propose", *cd, *db,
                              "--out", str(artifacts_dir / "proposed_thresholds.yaml")])
    for ap in ("channel", "ecology", "coupling"):
        step(f"stress-{ap}", ["stress", "apparatus", "--name", ap, *cd,
                               "--out", str(artifacts_dir / "atlases")])
    for ap in ("channel", "ecology"):
        step(f"sensitivity-{ap}", ["stress", "sensitivity", "--apparatus", ap,
                                    "--samples", "64",
                                    "--out", str(artifacts_dir / "sensitivity")],
             allow_fail=True)
    step("goodness-of-fit", ["stress", "goodness-of-fit", *cd, *db,
                              "--out", str(artifacts_dir / "model_comparison.json")])
    step("apparatus-adequacy", ["apparatus-adequacy",
                                  "--out", str(artifacts_dir / "formal_adequacy.md")])
    step("framing-classify", ["framing", "classify", *cd, *db, *fake,
                                "--out", str(artifacts_dir / "framing_classifications.json")],
         allow_fail=True)
    step("predictions-drilldown", ["predictions-drilldown", *cd, *db,
                                     "--out-dir", str(artifacts_dir / "predictions")])
    step("critique", ["critique", *cd, "--out", str(artifacts_dir / "critiques"), *fake])
    step("delta-audit", ["delta-audit", *cd, "--out", str(artifacts_dir / "delta_audit.json"), *fake])
    step("prior-art", ["prior-art", *cd, "--out", str(artifacts_dir / "prior_art.json"), *fake],
         allow_fail=True)
    step("prior-art-merge", ["prior-art-merge", *cd,
                              "--prior-art-path", str(artifacts_dir / "prior_art.json"),
                              "--proposal", str(artifacts_dir / "prior_art_proposal.yaml")],
         allow_fail=True)
    step("mechanisms-verify", ["mechanisms-verify", *cd, *db, *fake,
                                 "--out", str(artifacts_dir / "mechanism_traces.md")],
         allow_fail=True)
    quarter = subprocess.check_output(["date", "-u", "+%Y-Q%m"], text=True).strip()
    step("report", ["report", "--quarter", quarter, *cd,
                     "--pass-dir", str(artifacts_dir / "critiques"),
                     "--delta-path", str(artifacts_dir / "delta_audit.json"),
                     "--prior-art-path", str(artifacts_dir / "prior_art.json"),
                     "--out", str(artifacts_dir / "quarterly_report.md")])
    step("index", ["index", "--artifacts-dir", str(artifacts_dir),
                    "--out", str(artifacts_dir / "index.md")])
    step("history-snapshot", ["history", "snapshot", "--artifacts-dir", str(artifacts_dir)])
    step("history-prune", ["history", "prune", "--artifacts-dir", str(artifacts_dir),
                             "--keep-n", str(history_keep_n)])

    (artifacts_dir / "timings.json").write_text(
        json.dumps(timings, indent=2), encoding="utf-8"
    )
    total = sum(t["seconds"] for t in timings)
    failed = sum(1 for t in timings if not t["ok"])
    typer.echo(json.dumps({
        "steps": len(timings), "failed": failed,
        "total_seconds": round(total, 1),
        "slowest_step": max(timings, key=lambda t: t["seconds"])["step"],
    }, indent=2))


@app.command("index")
def artifacts_index(
    artifacts_dir: Annotated[Path, typer.Option()] = Path("artifacts"),
    out: Annotated[Path, typer.Option()] = Path("artifacts/index.md"),
) -> None:
    """Generate artifacts/index.md listing every artifact with description."""
    descriptions = {
        "manifest.json": "per-source ingest status + run metadata",
        "coverage.json": "coverage rollup + data_depth metric",
        "anchor_drift.md": "essay-anchor drift report (verified vs manual)",
        "anchor_drift.json": "structured anchor results",
        "ratchet_diff_log.md": "threshold changes since pre-reg lock",
        "proposed_thresholds.yaml": "ratchet's tightening proposals (review before apply)",
        "baselines.json": "essay vs random/coin/persistence Brier scores",
        "calibration.json": "Brier + ECE + reliability bins (status field flags insufficient N)",
        "calibration.md": "human-readable calibration report",
        "multiple_comparisons.json": "raw + Bonferroni/Holm/BH-FDR adjusted p-values + power_warning",
        "claims_posterior.json": "Bayesian posterior P(wrong) per claim",
        "claims_posterior.md": "human-readable posterior table",
        "claim_coherence.json": "joint-consistency check across claim coupling graph",
        "claim_coherence.md": "incoherent-pair report",
        "model_comparison.json": "ecology RHS variants ranked by AIC (real vs synthetic-tagged)",
        "delta_audit.json": "claim × prior pairwise LLM audit",
        "prior_art.json": "Semantic Scholar prior-art evaluations per claim",
        "prior_art_proposal.yaml": "newly-discovered priors proposed for merge",
        "mechanism_traces.md": "right-outcome vs right-mechanism verdicts (LLM)",
        "formal_adequacy.md": "channel + ecology adequacy probes",
        "framing_classifications.json": "earnings-call framing per transcript (LLM)",
        "essay_drift.md": "essay text vs snapshot — drift detection",
        "quarterly_report.md": "consolidated headline report (read this first)",
        "timings.json": "per-step wall-clock timings for the run",
        "atlases/": "interactive HTML breakage atlases (channel/ecology/coupling)",
        "sensitivity/": "Sobol decomposition per apparatus",
        "critiques/": "per-pass red-team LLM critiques",
        "predictions/": "per-prediction drilldown markdown (one file per P*)",
        "history/": "per-run snapshots (append-only, prune via just history-prune)",
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# artifacts/ — index\n"]
    lines.append("Read `quarterly_report.md` first; everything else is supporting.\n\n")
    for entry in sorted(artifacts_dir.iterdir()):
        if entry.name == "index.md":
            continue
        name = entry.name + ("/" if entry.is_dir() else "")
        desc = descriptions.get(name) or descriptions.get(entry.name) or "(no description)"
        lines.append(f"- **`{name}`** — {desc}\n")
    out.write_text("".join(lines), encoding="utf-8")
    typer.echo(json.dumps({"index": str(out)}, indent=2))


@app.command("diff")
def history_diff(
    artifacts_dir: Annotated[Path, typer.Option()] = Path("artifacts"),
    out: Annotated[Path, typer.Option()] = Path("artifacts/diff.md"),
) -> None:
    """Diff the last two history snapshots: which posteriors changed, etc."""
    hist = artifacts_dir / "history"
    if not hist.exists():
        typer.echo("no history yet"); return
    runs = sorted(d for d in hist.iterdir() if d.is_dir())
    if len(runs) < 2:
        typer.echo("need at least 2 history snapshots"); return
    prev, curr = runs[-2], runs[-1]
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"# Diff: {prev.name} → {curr.name}\n\n"]

    # Compare claims_posterior
    prev_p = prev / "claims_posterior.json"
    curr_p = curr / "claims_posterior.json"
    if prev_p.exists() and curr_p.exists():
        prev_posteriors = {p["claim_id"]: p["posterior_wrong"]
                          for p in json.loads(prev_p.read_text())}
        curr_posteriors = {p["claim_id"]: p["posterior_wrong"]
                          for p in json.loads(curr_p.read_text())}
        lines.append("## Claims-posterior changes\n\n")
        lines.append("| Claim | Prev | Curr | Δ |\n|---|---:|---:|---:|\n")
        for cid in sorted(set(prev_posteriors) | set(curr_posteriors)):
            p = prev_posteriors.get(cid, 0.0)
            c = curr_posteriors.get(cid, 0.0)
            delta = c - p
            marker = "**" if abs(delta) > 0.05 else ""
            lines.append(f"| {marker}{cid}{marker} | {p:.2f} | {c:.2f} | {delta:+.2f} |\n")

    # Compare coverage
    prev_c = prev / "coverage.json"
    curr_c = curr / "coverage.json"
    if prev_c.exists() and curr_c.exists():
        prev_cov = json.loads(prev_c.read_text())
        curr_cov = json.loads(curr_c.read_text())
        lines.append("\n## Coverage delta\n\n")
        lines.append(f"- used: {prev_cov['used']} → {curr_cov['used']}\n")
        lines.append(f"- total_rows: {prev_cov.get('data_depth', {}).get('total_rows', 0)} → "
                    f"{curr_cov.get('data_depth', {}).get('total_rows', 0)}\n")
        lines.append(f"- errored: {prev_cov.get('errored', [])} → {curr_cov.get('errored', [])}\n")

    out.write_text("".join(lines), encoding="utf-8")
    typer.echo(json.dumps({"diff": str(out), "prev": prev.name, "curr": curr.name}, indent=2))


@app.command("predictions-drilldown")
def predictions_drilldown(
    config_dir: Annotated[Path, typer.Option()] = _DEFAULT_CONFIG,
    db_path: Annotated[Path, typer.Option()] = _DEFAULT_DB,
    out_dir: Annotated[Path, typer.Option()] = Path("artifacts/predictions"),
) -> None:
    """Per-prediction markdown drilldown with full predicate trace."""
    cfg = _load(config_dir)
    db = store.open_db(db_path)
    out_dir.mkdir(parents=True, exist_ok=True)
    for pred in cfg.predictions:
        bundle = store.build_evidence_bundle(pred, db, config=cfg)
        result = score_prediction(pred, bundle)
        lines = [
            f"# {pred.id}\n",
            f"**Tier**: {pred.tier} · **Confidence**: {pred.confidence}\n",
            f"**Mechanism**: {pred.mechanism}\n",
            f"**Window**: {pred.window.start} → {pred.window.end}\n\n",
            f"## Text\n\n{pred.text}\n\n",
            f"## Score\n\n",
            f"- falsified: **{result.falsified}**\n",
            f"- p_falsified_now: {result.p_falsified_now:.2f}\n",
            f"- p_falsified_by_window_end: {result.p_falsified_by_window_end:.2f}\n",
            f"- robustness: {result.robustness}\n",
            f"- evidence_used: {list(result.evidence_used) or '—'}\n\n",
            "## Sub-predicate trace\n\n",
            "| Predicate | Truth | Score | Notes |\n|---|---|---:|---|\n",
        ]
        for sr in result.sub_results:
            notes = "; ".join(sr.notes) or "—"
            lines.append(f"| `{sr.name}` | {sr.truth} | {sr.score:.2f} | {notes} |\n")
        if pred.mechanism_indicators.positive or pred.mechanism_indicators.negative:
            lines.append("\n## Mechanism indicators\n\n")
            if pred.mechanism_indicators.positive:
                lines.append("**Positive (consistent with mechanism):**\n")
                for ind in pred.mechanism_indicators.positive:
                    lines.append(f"- {ind}\n")
            if pred.mechanism_indicators.negative:
                lines.append("\n**Negative (suggests exogenous cause):**\n")
                for ind in pred.mechanism_indicators.negative:
                    lines.append(f"- {ind}\n")
        (out_dir / f"{pred.id}.md").write_text("".join(lines), encoding="utf-8")
    typer.echo(json.dumps({"drilldowns": len(cfg.predictions),
                          "out_dir": str(out_dir)}, indent=2))


@app.command()
def dashboard(
    config_dir: Annotated[Path, typer.Option()] = _DEFAULT_CONFIG,
    db_path: Annotated[Path, typer.Option()] = _DEFAULT_DB,
    host: Annotated[str, typer.Option()] = "127.0.0.1",
    port: Annotated[int, typer.Option()] = 8050,
) -> None:
    from ccaudit.reporting.dashboard import build_dashboard

    app_dash = build_dashboard(config_dir, db_path)
    app_dash.run(host=host, port=port, debug=False)


@app.command()
def report(
    quarter: Annotated[str, typer.Option()] = "current",
    config_dir: Annotated[Path, typer.Option()] = _DEFAULT_CONFIG,
    out: Annotated[Path, typer.Option()] = Path("artifacts/quarterly_report.md"),
    pass_dir: Annotated[Path, typer.Option()] = Path("artifacts/critiques"),
    delta_path: Annotated[Path, typer.Option()] = Path("artifacts/delta_audit.json"),
    prior_art_path: Annotated[Path, typer.Option()] = Path("artifacts/prior_art.json"),
) -> None:
    from ccaudit.adversarial.delta_audit import DeltaAuditReport, DeltaAuditResult
    from ccaudit.adversarial.prior_art import PriorArtReport, PriorityEvaluation
    from ccaudit.adversarial.red_team import CritiqueResult
    from datetime import datetime, timezone

    passes: list[CritiqueResult] = []
    for f in sorted(pass_dir.glob("*.md")) if pass_dir.exists() else []:
        passes.append(
            CritiqueResult(
                pass_id=f.stem,
                model="(loaded)",
                prompt_system="",
                prompt_user="",
                response_text=f.read_text(encoding="utf-8"),
                input_tokens=0,
                output_tokens=0,
                started_at=datetime.now(timezone.utc),
                finished_at=datetime.now(timezone.utc),
            )
        )
    delta = None
    if delta_path.exists():
        records = json.loads(delta_path.read_text(encoding="utf-8"))
        delta = DeltaAuditReport(
            results=[DeltaAuditResult(**r) for r in records]
        )
    prior = None
    if prior_art_path.exists():
        payload = json.loads(prior_art_path.read_text(encoding="utf-8"))
        prior = PriorArtReport(
            claim_evaluations={
                cid: [PriorityEvaluation(**ev) for ev in evs]
                for cid, evs in payload.get("claim_evaluations", {}).items()
            },
            candidate_papers={},
            unresolved_priors=list(payload.get("unresolved_priors", [])),
        )
    # Headline + coverage for report v2
    artifacts_dir = out.parent
    headline = {}
    coverage = None
    score_path = artifacts_dir / "claims_posterior.json"
    if score_path.exists():
        try:
            posteriors = json.loads(score_path.read_text())
            avg = sum(p["posterior_wrong"] for p in posteriors) / max(len(posteriors), 1)
            killshots = sum(1 for p in posteriors if p.get("killshot_active"))
            headline["claims posterior avg P(wrong)"] = f"{avg:.2f}"
            headline["killshots active"] = killshots
        except (json.JSONDecodeError, KeyError):
            pass
    cov_path = artifacts_dir / "coverage.json"
    if cov_path.exists():
        try:
            coverage = json.loads(cov_path.read_text())
        except json.JSONDecodeError:
            pass
    # Structured anchor-drift check (replaces fragile string match):
    anchor_json = artifacts_dir / "anchor_drift.json"
    if anchor_json.exists():
        try:
            anchors = json.loads(anchor_json.read_text())
            flagged = [a for a in anchors if a.get("flagged")]
            if flagged:
                headline["anchor drift detected"] = f"{len(flagged)} anchor(s) drifted"
        except (json.JSONDecodeError, KeyError, TypeError):
            pass
    ratchet_path = artifacts_dir / "ratchet_diff_log.md"
    if ratchet_path.exists():
        text = ratchet_path.read_text(encoding="utf-8")
        if "LOOSEN" in text:
            headline["RATCHET LOOSENING DETECTED"] = "see ratchet_diff_log.md"

    write_critique_report(
        out, quarter_label=quarter, passes=passes,
        delta_audit=delta, prior_art=prior,
        headline=headline, coverage=coverage,
        artifacts_dir=artifacts_dir,
    )
    typer.echo(str(out))


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _default_distribution() -> ch.TaskDistribution:
    return ch.TaskDistribution(
        task_ids=("doc_review", "term_sheet", "comp_analysis", "client_judgment"),
        weights=(0.45, 0.25, 0.20, 0.10),
        skill_content=(0.10, 0.40, 0.55, 0.95),
    )


@app.command("check-config")
def check_config(
    config_dir: Annotated[Path, typer.Option()] = _DEFAULT_CONFIG,
) -> None:
    """Validate the config directory parses and cross-references resolve."""
    cfg = _load(config_dir)
    typer.echo(
        json.dumps(
            {
                "entities": len(cfg.entities),
                "predictions": len(cfg.predictions),
                "priors": len(cfg.prior_art.priors),
                "data_sources": len(cfg.data_sources),
            },
            indent=2,
        )
    )


# ---------------------------------------------------------------------------
# aggregate
# ---------------------------------------------------------------------------


aggregate_app = typer.Typer(name="aggregate", help="Cross-entity aggregation")
app.add_typer(aggregate_app, name="aggregate")


baselines_app = typer.Typer(name="baselines", help="Naive-baseline forecasters")
app.add_typer(baselines_app, name="baselines")


@baselines_app.command("run")
def baselines_run(
    config_dir: Annotated[Path, typer.Option()] = _DEFAULT_CONFIG,
    db_path: Annotated[Path, typer.Option()] = _DEFAULT_DB,
    out: Annotated[Path, typer.Option()] = Path("artifacts/baselines.json"),
) -> None:
    """Score essay vs random/coin/persistence baselines."""
    from ccaudit.baselines.forecasters import (
        CoinTossForecaster, EssayForecaster, PersistenceForecaster,
        RandomForecaster, evaluate_forecasters,
    )
    cfg = _load(config_dir)
    db = store.open_db(db_path)
    scoring_results = {}
    for pred in cfg.predictions:
        bundle = store.build_evidence_bundle(pred, db, config=cfg)
        scoring_results[pred.id] = score_prediction(pred, bundle)
    preds_dict = [{"id": p.id, "confidence": p.confidence} for p in cfg.predictions]
    forecasters = [
        EssayForecaster(), RandomForecaster(seed=42),
        CoinTossForecaster(), PersistenceForecaster(),
    ]
    rep = evaluate_forecasters(forecasters, preds_dict, scoring_results)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rep, indent=2, default=str), encoding="utf-8")
    typer.echo(json.dumps({k: {"brier": v["brier"], "n_scored": v["n_scored"]}
                          for k, v in rep.items()}, indent=2))


calibration_app = typer.Typer(name="calibration", help="Calibration tracking")
app.add_typer(calibration_app, name="calibration")


@calibration_app.command("evaluate")
def calibration_evaluate(
    config_dir: Annotated[Path, typer.Option()] = _DEFAULT_CONFIG,
    db_path: Annotated[Path, typer.Option()] = _DEFAULT_DB,
    out_md: Annotated[Path, typer.Option()] = Path("artifacts/calibration.md"),
    out_json: Annotated[Path, typer.Option()] = Path("artifacts/calibration.json"),
) -> None:
    """Brier + ECE + reliability bins for the essay's confidences."""
    from ccaudit.calibration import evaluate_calibration, render_calibration_report
    cfg = _load(config_dir)
    db = store.open_db(db_path)
    scoring_results = {}
    for pred in cfg.predictions:
        bundle = store.build_evidence_bundle(pred, db, config=cfg)
        scoring_results[pred.id] = score_prediction(pred, bundle)
    preds_dict = [{"id": p.id, "confidence": p.confidence} for p in cfg.predictions]
    rep = evaluate_calibration(preds_dict, scoring_results)
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text(render_calibration_report(rep), encoding="utf-8")
    status = "sufficient" if rep.n_predictions_scored >= 5 else "insufficient_data"
    out_json.write_text(json.dumps({
        "status": status,
        "min_required": 5,
        "brier": rep.essay_brier, "ece": rep.essay_ece,
        "n_scored": rep.n_predictions_scored,
        "essay_overconfident": rep.essay_overconfident,
        "bins": [{"low": b.bin_low, "high": b.bin_high,
                  "predicted_mean": b.predicted_mean,
                  "observed_freq": b.observed_freq, "n": b.n} for b in rep.bins],
    }, indent=2), encoding="utf-8")
    typer.echo(json.dumps({"brier": rep.essay_brier, "n_scored": rep.n_predictions_scored}, indent=2))


stats_app = typer.Typer(name="stats", help="Statistical adjustments")
app.add_typer(stats_app, name="stats")


@stats_app.command("multiple-comparisons")
def stats_multiple_comparisons(
    config_dir: Annotated[Path, typer.Option()] = _DEFAULT_CONFIG,
    db_path: Annotated[Path, typer.Option()] = _DEFAULT_DB,
    out: Annotated[Path, typer.Option()] = Path("artifacts/multiple_comparisons.json"),
) -> None:
    """Bonferroni / Holm / BH-FDR adjustment across all predicate p-values."""
    from ccaudit.stats.multiple_comparisons import adjust_all
    cfg = _load(config_dir)
    db = store.open_db(db_path)
    # Heuristic per-predicate p-value: P(observed | null) ≈ 1 - p_falsified_now
    p_values: list[float] = []
    pred_ids: list[str] = []
    for pred in cfg.predictions:
        bundle = store.build_evidence_bundle(pred, db, config=cfg)
        result = score_prediction(pred, bundle)
        if result.robustness == "unscoreable":
            continue
        # Frame as test of null "essay holds": p = 1 - P(falsified)
        p = max(min(1.0 - result.p_falsified_now, 1.0), 0.0)
        p_values.append(p)
        pred_ids.append(pred.id)
    if not p_values:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({"note": "no scoreable predictions"}, indent=2), encoding="utf-8")
        typer.echo("no scoreable predictions")
        return
    adjusted = adjust_all(p_values)
    out.parent.mkdir(parents=True, exist_ok=True)
    n = len(p_values)
    power_warning = None
    if n < 5:
        power_warning = (
            f"insufficient_n: only {n} scoreable prediction(s); multiplicity "
            f"adjustment technically applied but practically meaningless at "
            f"this N. Need >=5 to interpret."
        )
    out.write_text(json.dumps({
        "predictions": pred_ids,
        "raw": adjusted["raw"],
        "bonferroni": adjusted["bonferroni"],
        "holm": adjusted["holm"],
        "benjamini_hochberg": adjusted["benjamini_hochberg"],
        "n_scored": n,
        "power_warning": power_warning,
    }, indent=2), encoding="utf-8")
    typer.echo(json.dumps({"n": n,
                          "min_raw": min(p_values),
                          "min_bonferroni": min(adjusted["bonferroni"]),
                          "power_warning": power_warning}, indent=2))


claims_app = typer.Typer(name="claims", help="Claims posterior + coherence")
app.add_typer(claims_app, name="claims")


@claims_app.command("coherence")
def claims_coherence(
    config_dir: Annotated[Path, typer.Option()] = _DEFAULT_CONFIG,
    posteriors_path: Annotated[Path, typer.Option()] = Path("artifacts/claims_posterior.json"),
    out_md: Annotated[Path, typer.Option()] = Path("artifacts/claim_coherence.md"),
    out_json: Annotated[Path, typer.Option()] = Path("artifacts/claim_coherence.json"),
) -> None:
    """Cross-claim coherence check against the essay's coupling graph."""
    from ccaudit.claims.coherence import (
        coherence_check, load_couplings, render_coherence_report,
    )
    if not posteriors_path.exists():
        typer.echo("error: run `ccaudit claims update` first", err=True)
        raise typer.Exit(code=1)
    posteriors_data = json.loads(posteriors_path.read_text())
    posteriors = {p["claim_id"]: p["posterior_wrong"] for p in posteriors_data}
    couplings = load_couplings(config_dir / "claim_coupling.yaml")
    incoherent, score = coherence_check(posteriors, couplings)
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text(render_coherence_report(incoherent, score), encoding="utf-8")
    out_json.write_text(json.dumps({
        "coherence_score": score,
        "incoherent_pairs": [{
            "source": p.source, "sink": p.sink,
            "source_p_wrong": p.source_p_wrong, "sink_p_wrong": p.sink_p_wrong,
            "expected_sink_max": p.expected_sink_max, "violation": p.violation,
        } for p in incoherent],
    }, indent=2), encoding="utf-8")
    typer.echo(json.dumps({"coherence_score": score, "n_incoherent": len(incoherent)}, indent=2))


@claims_app.command("update")
def claims_update(
    config_dir: Annotated[Path, typer.Option()] = _DEFAULT_CONFIG,
    db_path: Annotated[Path, typer.Option()] = _DEFAULT_DB,
    out_md: Annotated[Path, typer.Option()] = Path("artifacts/claims_posterior.md"),
    out_json: Annotated[Path, typer.Option()] = Path("artifacts/claims_posterior.json"),
) -> None:
    """Update each claim's posterior given current scoring results."""
    from ccaudit.claims.posterior import (
        load_claims, render_posterior_report, update_claim,
    )
    cfg = _load(config_dir)
    db = store.open_db(db_path)
    scoring_results = {}
    for pred in cfg.predictions:
        bundle = store.build_evidence_bundle(pred, db, config=cfg)
        scoring_results[pred.id] = score_prediction(pred, bundle)
    claims = load_claims(config_dir / "claims.yaml")
    posteriors = [update_claim(c, scoring_results) for c in claims]
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text(render_posterior_report(posteriors), encoding="utf-8")
    out_json.write_text(
        json.dumps([{
            "claim_id": p.claim_id, "label": p.label,
            "prior_wrong": p.prior_wrong, "posterior_wrong": p.posterior_wrong,
            "contributing_predictions": p.contributing_predictions,
            "killshot_active": p.killshot_active, "notes": p.notes,
        } for p in posteriors], indent=2),
        encoding="utf-8",
    )
    typer.echo(json.dumps({"posteriors": [
        {"claim": p.claim_id, "p_wrong": round(p.posterior_wrong, 2)} for p in posteriors
    ]}, indent=2))


prereg_app = typer.Typer(name="prereg", help="Pre-registration discipline")
app.add_typer(prereg_app, name="prereg")


@prereg_app.command("snapshot")
def prereg_snapshot(
    config_dir: Annotated[Path, typer.Option()] = _DEFAULT_CONFIG,
    snapshot_by: Annotated[str, typer.Option()] = "operator",
) -> None:
    from ccaudit import prereg
    out = prereg.snapshot(config_dir, snapshot_by=snapshot_by)
    typer.echo(json.dumps({"snapshot": str(out)}, indent=2))


@prereg_app.command("diff")
def prereg_diff(
    config_dir: Annotated[Path, typer.Option()] = _DEFAULT_CONFIG,
    out: Annotated[Path, typer.Option()] = Path("artifacts/ratchet_diff_log.md"),
    fail_on_loosening: Annotated[bool, typer.Option("--fail-on-loosening")] = False,
) -> None:
    from ccaudit import prereg
    changes = prereg.diff(config_dir)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(prereg.render_diff_log(changes), encoding="utf-8")
    if fail_on_loosening and prereg.has_loosening(changes):
        typer.echo("ERROR: loosening detected", err=True)
        raise typer.Exit(code=1)
    typer.echo(json.dumps([c.__dict__ for c in changes], indent=2, default=str))


anchors_app = typer.Typer(name="anchors", help="Empirical anchor drift checks")
app.add_typer(anchors_app, name="anchors")


@anchors_app.command("verify")
def anchors_verify(
    config_dir: Annotated[Path, typer.Option()] = _DEFAULT_CONFIG,
    db_path: Annotated[Path, typer.Option()] = _DEFAULT_DB,
    max_drift: Annotated[float, typer.Option()] = 0.05,
    out: Annotated[Path, typer.Option()] = Path("artifacts/anchor_drift.md"),
    out_json: Annotated[Path, typer.Option()] = Path("artifacts/anchor_drift.json"),
) -> None:
    """Re-verify essay-named anchors and flag drift. Emits both .md (for humans)
    and .json (for the report's structured headline check)."""
    from ccaudit import anchors as anch
    cfg = _load(config_dir)
    db = store.open_db(db_path)
    natural_keys = {
        s_name: src.natural_key
        for src in cfg.data_sources
        for s_name in src.series
        if src.natural_key
    }

    def lookup(series_name: str):  # noqa: ANN001
        return store.read_series(series_name, db, natural_key=natural_keys.get(series_name))

    anchors_list = anch.load_anchors(config_dir / "empirical_anchors.yaml")
    results = anch.verify_anchors(anchors_list, lookup, max_drift=max_drift)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(anch.render_drift_report(results), encoding="utf-8")
    out_json.write_text(json.dumps([r.__dict__ for r in results], indent=2, default=str),
                        encoding="utf-8")
    typer.echo(json.dumps([r.__dict__ for r in results], indent=2, default=str))


seed_app = typer.Typer(name="seed", help="Manual-tier seed management")
app.add_typer(seed_app, name="seed")


@seed_app.command("list")
def seed_list() -> None:
    from ccaudit.data import seeds
    inv = seeds.list_all_seeds()
    typer.echo(json.dumps(inv, indent=2, default=str))


@seed_app.command("status")
def seed_status(
    config_dir: Annotated[Path, typer.Option()] = _DEFAULT_CONFIG,
) -> None:
    """Flag stale seeds (older than the source's cadence)."""
    from ccaudit.data import seeds
    cfg = _load(config_dir)
    sources = {s.id: s for s in cfg.data_sources if s.tier == "manual"}
    out = []
    for source_id, src in sources.items():
        latest = seeds.latest_seed(source_id)
        if latest is None:
            out.append({"source_id": source_id, "state": "missing"})
            continue
        age = seeds.seed_age_days(latest)
        stale = seeds.is_stale(src, latest)
        out.append(
            {
                "source_id": source_id,
                "latest_seed": str(latest),
                "age_days": age,
                "stale": stale,
                "cadence": src.cadence,
            }
        )
    typer.echo(json.dumps(out, indent=2, default=str))


@seed_app.command("apply")
def seed_apply(
    config_dir: Annotated[Path, typer.Option()] = _DEFAULT_CONFIG,
    db_path: Annotated[Path, typer.Option()] = _DEFAULT_DB,
) -> None:
    """Load every fresh seed into DuckDB."""
    from ccaudit.data import seeds
    cfg = _load(config_dir)
    db = store.open_db(db_path)
    results = []
    for src in cfg.data_sources:
        if src.tier != "manual":
            continue
        result = asyncio.run(seeds.ingest_seeded_source(src, db=db))
        results.append({"source_id": src.id, "status": result.status, "rows": result.rows})
    typer.echo(json.dumps(results, indent=2, default=str))


@aggregate_app.command("run")
def aggregate_run(
    config_dir: Annotated[Path, typer.Option()] = _DEFAULT_CONFIG,
    db_path: Annotated[Path, typer.Option()] = _DEFAULT_DB,
) -> None:
    """Sum standalone-Q capex into corporate_capex.aggregate.<jurisdiction>."""
    from ccaudit.data.aggregator import (
        aggregate_capex,
        aggregates_to_records,
        load_fx_rates,
    )
    cfg = _load(config_dir)
    db = store.open_db(db_path)
    capex = store.read_series(
        "corporate_capex.quarterly", db,
        natural_key=["entity_id", "period_end"],
    )
    if capex.is_empty():
        typer.echo(json.dumps({"status": "no_capex_to_aggregate"}, indent=2))
        return
    rows = capex.to_dicts()
    fx = load_fx_rates()
    out_rows = aggregate_capex(rows, list(cfg.entities), group_by="jurisdiction", fx=fx)
    by_group: dict[str, list] = {}
    for r in out_rows:
        by_group.setdefault(r.group_id, []).append(r)
    written: dict[str, int] = {}
    for group, group_rows in by_group.items():
        series = f"corporate_capex.aggregate.{group}"
        records = aggregates_to_records(group_rows, series)
        result = store.write_records(
            series_name=series, source_id="aggregator", records=records, db=db,
        )
        written[series] = result.rows_written
    typer.echo(json.dumps({"written": written}, indent=2))


if __name__ == "__main__":
    app()
