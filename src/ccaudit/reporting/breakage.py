"""Visualizers for the breakage atlas."""

from __future__ import annotations

from pathlib import Path

import plotly.graph_objects as go

from ccaudit.stress.atlas import BreakageAtlas


def render_atlas_html(atlas: BreakageAtlas, out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df = atlas.frame
    if df.is_empty():
        out_path.write_text("<html><body><h1>empty atlas</h1></body></html>", encoding="utf-8")
        return out_path

    if atlas.apparatus == "channel":
        x = "alpha"
        y = "variance_floor" if "variance_floor" in df.columns else "kappa"
        z = "capacity_bound"
    else:
        x = "K_W"
        y = "a" if "a" in df.columns else "h"
        z = "dynamics_class"
    x_vals = df.get_column(x).to_list() if x in df.columns else df.row(0)
    if y not in df.columns:
        y = next((c for c in df.columns if c not in {x, z, "past_threshold"}), x)
    fig = go.Figure(
        data=go.Heatmap(
            x=df.get_column(x).to_list(),
            y=df.get_column(y).to_list(),
            z=df.get_column(z).to_list(),
            colorscale="RdBu",
            colorbar=dict(title=z),
        )
    )
    fig.update_layout(
        title=f"Breakage atlas — apparatus {atlas.apparatus} (n_breakage={atlas.breakage_count})",
        xaxis_title=x,
        yaxis_title=y,
    )
    fig.write_html(str(out_path), include_plotlyjs="cdn")
    return out_path
