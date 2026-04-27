"""Markdown critique report assembly.

Each pass / delta-audit / prior-art result becomes a discrete section. The
report is reproducible from the underlying artifacts.
"""

from __future__ import annotations

from datetime import datetime, timezone
from io import StringIO
from pathlib import Path

from ccaudit.adversarial.delta_audit import DeltaAuditReport
from ccaudit.adversarial.prior_art import PriorArtReport
from ccaudit.adversarial.red_team import CritiqueResult


def write_critique_report(
    out_path: Path,
    *,
    quarter_label: str,
    passes: list[CritiqueResult],
    delta_audit: DeltaAuditReport | None,
    prior_art: PriorArtReport | None,
    headline: dict | None = None,
    coverage: dict | None = None,
    artifacts_dir: Path | None = None,
) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    buf = StringIO()
    buf.write(f"# Adversarial audit report — {quarter_label}\n\n")
    buf.write(
        f"_Generated {datetime.now(timezone.utc).isoformat(timespec='seconds')}_\n\n"
    )
    if headline:
        buf.write("## Headline\n\n")
        for k, v in headline.items():
            buf.write(f"- **{k}**: {v}\n")
        buf.write("\n")
    if coverage:
        buf.write("## Source coverage\n\n")
        buf.write(f"- Sources contributing: {coverage.get('used', 0)} / {coverage.get('total', 0)}\n")
        skipped_manual = coverage.get("skipped_manual") or []
        skipped_no_creds = coverage.get("skipped_no_creds") or []
        if skipped_manual:
            buf.write(f"- Skipped (manual seed pending): {', '.join(skipped_manual)}\n")
        if skipped_no_creds:
            buf.write(f"- Skipped (no creds): {', '.join(skipped_no_creds)}\n")
        buf.write("\n")
    if artifacts_dir:
        atlas_dir = artifacts_dir / "atlases"
        if atlas_dir.exists():
            buf.write("## Atlases\n\n")
            for f in sorted(atlas_dir.glob("*.html")):
                rel = f.relative_to(out_path.parent) if out_path.parent in f.parents else f
                buf.write(f"- [{f.name}]({rel})\n")
            buf.write("\n")
    buf.write("## Red-team passes\n\n")
    if not passes:
        buf.write("_No passes ran._\n\n")
    for p in passes:
        buf.write(f"### Pass `{p.pass_id}` — model `{p.model}`\n\n")
        buf.write(
            f"_started {p.started_at.isoformat(timespec='seconds')} → "
            f"finished {p.finished_at.isoformat(timespec='seconds')} — "
            f"{p.input_tokens}→{p.output_tokens} tokens_\n\n"
        )
        buf.write("```text\n")
        buf.write(p.response_text.strip())
        buf.write("\n```\n\n")

    buf.write("## Delta audit\n\n")
    if delta_audit is None or not delta_audit.results:
        buf.write("_No delta audit ran this quarter._\n\n")
    else:
        buf.write("| Claim | Prior | Δ strength | Failure modes |\n")
        buf.write("|---|---|---:|---|\n")
        for r in delta_audit.results:
            modes = ", ".join(r.failure_modes) or "—"
            buf.write(
                f"| {r.claim_id} | {r.prior_id} | {r.delta_strength:.2f} | {modes} |\n"
            )
        buf.write("\n")
        for r in delta_audit.results:
            buf.write(f"#### {r.claim_id} vs {r.prior_id}\n\n")
            buf.write(f"{r.rationale.strip() or '_no rationale_'}\n\n")

    buf.write("## Prior-art findings\n\n")
    if prior_art is None or not prior_art.claim_evaluations:
        buf.write("_No prior-art audit ran this quarter._\n\n")
    else:
        for claim_id, evaluations in sorted(prior_art.claim_evaluations.items()):
            buf.write(f"### Claim `{claim_id}`\n\n")
            top = sorted(evaluations, key=lambda e: -e.priority_strength)[:10]
            buf.write("| Paper | Priority strength | Rationale |\n")
            buf.write("|---|---:|---|\n")
            for ev in top:
                rationale = (ev.rationale or "—").replace("\n", " ")[:240]
                buf.write(f"| `{ev.paper_id}` | {ev.priority_strength:.2f} | {rationale} |\n")
            buf.write("\n")

    out_path.write_text(buf.getvalue(), encoding="utf-8")
    return out_path
