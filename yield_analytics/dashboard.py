"""Interactive Dash app: python -m yield_analytics.dashboard  ->  http://127.0.0.1:8050"""
import plotly.express as px
from dash import Dash, Input, Output, dcc, html

from yield_analytics.analyze import bin_pareto, classify_all, lot_summary, tune
from yield_analytics.generate_data import generate

tdf, tlab = generate(42)
THR, _ = tune(tdf, tlab)
DF, _ = generate(7)
PRED = classify_all(DF, THR)

app = Dash(__name__)
app.layout = html.Div([
    html.H2("Wafer-sort yield dashboard (synthetic data)"),
    dcc.Dropdown(id="wafer", options=[{"label": f"Wafer {w}", "value": int(w)} for w in PRED.wafer],
                 value=int(PRED.wafer.iloc[0]), clearable=False, style={"width": "240px"}),
    html.Div(id="verdict", style={"margin": "8px 0"}),
    html.Div([dcc.Graph(id="map", style={"width": "48%", "display": "inline-block"}),
              dcc.Graph(id="lots", figure=px.bar(lot_summary(DF), x="lot", y="pass_rate", title="Lot pass rate"),
                        style={"width": "48%", "display": "inline-block"})]),
    dcc.Graph(figure=px.bar(bin_pareto(DF), title="Fail-bin Pareto (all wafers)")),
])


@app.callback(Output("map", "figure"), Output("verdict", "children"), Input("wafer", "value"))
def show(w):
    dw = DF[DF.wafer == w].copy()
    dw["result"] = dw["bin"]
    fig = px.scatter(dw, x="x", y="y", color="result", title=f"Wafer {w} map", height=520,
                     color_discrete_map={"PASS": "#bdc3c7"})
    fig.update_yaxes(scaleanchor="x")
    pat = PRED[PRED.wafer == w].pred_pattern.iloc[0]
    return fig, f"Detected pattern: {pat} | pass rate {dw.passed.mean():.1%}"


if __name__ == "__main__":
    app.run(debug=False)
