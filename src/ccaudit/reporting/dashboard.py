"""Plotly-Dash live dashboard.

Headline metric: count of currently-falsified predictions. The dashboard
iterates over predictions defined in config and renders each identically; new
predictions appear automatically.
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import plotly.graph_objects as go
from dash import Dash, dash_table, dcc, html

from ccaudit.config import AppConfig, load_config
from ccaudit.data import store
from ccaudit.predictions.scoring import score_prediction


def build_dashboard(config_dir: Path, db_path: Path) -> Dash:
    config = load_config(config_dir)
    db = store.open_db(db_path)
    app = Dash("ccaudit")
    app.layout = _layout(config, db)
    return app


def _layout(config: AppConfig, db: duckdb.DuckDBPyConnection) -> html.Div:
    rows = []
    falsified = 0
    for pred in config.predictions:
        bundle = store.build_evidence_bundle(pred, db)
        result = score_prediction(pred, bundle)
        rows.append(
            {
                "prediction": pred.id,
                "tier": pred.tier,
                "confidence": pred.confidence,
                "falsified": "✓" if result.falsified else "—",
                "p_now": round(result.p_falsified_now, 2),
                "p_window_end": round(result.p_falsified_by_window_end, 2),
                "robustness": result.robustness,
                "evidence_used": ", ".join(result.evidence_used) or "—",
            }
        )
        falsified += int(result.falsified)
    table = dash_table.DataTable(
        data=rows,
        columns=[{"name": k, "id": k} for k in rows[0]] if rows else [],
        sort_action="native",
        style_cell={"fontFamily": "monospace", "padding": "6px"},
    )
    headline = html.H1(
        f"Currently falsified: {falsified} / {len(config.predictions)}",
        style={"color": "#b00020" if falsified > 0 else "#222"},
    )
    bars = go.Figure(
        data=[
            go.Bar(
                x=[r["prediction"] for r in rows],
                y=[r["p_window_end"] for r in rows],
                marker_color=[
                    "#b00020" if r["falsified"] == "✓" else "#888" for r in rows
                ],
            )
        ]
    )
    bars.update_layout(
        title="P(falsified by window end)",
        xaxis_tickangle=-45,
        yaxis_range=[0.0, 1.0],
    )
    return html.Div(
        [
            html.Header(html.H2("ccaudit — adversarial audit dashboard")),
            headline,
            dcc.Graph(figure=bars),
            html.H3("Predictions"),
            table,
        ],
        style={"fontFamily": "system-ui", "padding": "24px"},
    )
