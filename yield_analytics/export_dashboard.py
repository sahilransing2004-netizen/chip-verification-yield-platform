"""Build results/yield_dashboard.html (static, open in any browser) from held-out data."""
import os

import plotly.graph_objects as go
from plotly.subplots import make_subplots

from yield_analytics.analyze import (DEFAULT_THR, bin_pareto, classify_all,
                                     lot_summary, tune)
from yield_analytics.generate_data import PATTERNS, generate

COLORS = {"none": "#7f8c8d", "edge_ring": "#e67e22", "cluster": "#c0392b",
          "scratch": "#8e44ad", "center": "#2980b9"}


def build(out="results"):
    tdf, tlab = generate(42)
    thr, _ = tune(tdf, tlab)
    df, _ = generate(7)
    pred = classify_all(df, thr)
    lots = lot_summary(df)
    pareto = bin_pareto(df)

    fig = make_subplots(
        rows=3, cols=3, specs=[[{"colspan": 2}, None, {}], [{"colspan": 3}, None, None], [{}, {}, {}]],
        subplot_titles=["Pass rate per wafer (colour = detected pattern)", "Lot pass rate",
                        "", "Example wafer maps: first wafer of each detected pattern", "", ""],
        vertical_spacing=0.12)
    for p in PATTERNS:
        sub = pred[pred.pred_pattern == p]
        rates = [df[df.wafer == w].passed.mean() for w in sub.wafer]
        fig.add_trace(go.Bar(x=sub.wafer, y=rates, name=p, marker_color=COLORS[p]), row=1, col=1)
    fig.add_trace(go.Bar(x=[f"Lot {l}" for l in lots.lot], y=lots.pass_rate,
                         marker_color="#34495e", showlegend=False), row=1, col=3)
    fig.update_yaxes(range=[0.5, 1.0], row=1, col=1)
    fig.update_yaxes(range=[0.5, 1.0], row=1, col=3)

    shown = [p for p in ["edge_ring", "cluster", "scratch"] if (pred.pred_pattern == p).any()]
    for i, p in enumerate(shown):
        w = int(pred[pred.pred_pattern == p].wafer.iloc[0])
        dw = df[df.wafer == w]
        fail = dw[~dw.passed]
        fig.add_trace(go.Scatter(x=dw.x, y=dw.y, mode="markers", marker=dict(size=5, color="#bdc3c7"),
                                 showlegend=False, name="pass"), row=3, col=i + 1)
        fig.add_trace(go.Scatter(x=fail.x, y=fail.y, mode="markers", marker=dict(size=6, color=COLORS[p]),
                                 showlegend=False, name=f"wafer {w} fails ({p})"), row=3, col=i + 1)
        fig.update_xaxes(title_text=f"wafer {w}: {p}", row=3, col=i + 1)
    fig.update_layout(height=980, barmode="group", title="Wafer-sort yield analytics (synthetic data, held-out seed 7)",
                      template="plotly_white")
    os.makedirs(out, exist_ok=True)
    path = f"{out}/yield_dashboard.html"
    fig.write_html(path, include_plotlyjs="cdn")
    return path


if __name__ == "__main__":
    print(build())
