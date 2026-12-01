"""Stage 6 - Rule-based chart selection. Plotly is imported lazily so selection logic is cheap."""
import numpy as np
import pandas as pd
from .profile import cols_of
from .analyze import time_series, agg_for
from .fmt import is_money

TEMPLATE = "simple_white"
PALETTE = ["#2F5D50", "#1A1A1A", "#B08968", "#8A8A85", "#6F9283", "#C9B79C", "#4A4A46", "#A9BDB3"]
DIVERGING = ["#2F5D50", "#FAFAF8", "#B5523B"]
KIND_CAP = {"line": 2, "heatmap": 1, "geo": 1, "scatter": 2, "group": 2, "bar": 2, "donut": 1, "hist": 2}


def _px():
    import plotly.express as px
    return px


def _go():
    import plotly.graph_objects as go
    return go


def _style(fig, title):
    fig.update_layout(
        title=dict(text=title, x=0, font=dict(size=15)), template=TEMPLATE, colorway=PALETTE, height=400,
        margin=dict(l=40, r=20, t=56, b=40), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, system-ui, -apple-system, Segoe UI, sans-serif", size=12, color="#1A1A1A"),
        hoverlabel=dict(bgcolor="#1A1A1A", bordercolor="#1A1A1A", font=dict(color="#FAFAF8", size=12)))
    fig.update_xaxes(showgrid=False, linecolor="#D9D6CF")
    fig.update_yaxes(gridcolor="#ECE9E3", linecolor="#D9D6CF")
    return fig


# ---------- builders ----------
def _cur(fig, money, x=None, y=None):
    """Prefix monetary axes with the rupee sign."""
    if y is not None and y in money:
        fig.update_yaxes(tickprefix="₹", separatethousands=True)
    if x is not None and x in money:
        fig.update_xaxes(tickprefix="₹", separatethousands=True)
    return fig


def _line(df, d, n, money=()):
    g, p = time_series(df, d, n)
    label = {"D": "day", "W": "week", "M": "month", "Y": "year"}[p]
    fig = _px().line(x=g.index, y=g.values, markers=len(g) < 40,
                     labels={"x": label.title(), "y": f"{agg_for(n)} of {n}" + (" (₹)" if n in money else "")})
    return _cur(_style(fig, f"{n} over time (by {label})"), money, y=n)


def _heatmap(df, nums):
    corr = df[nums].corr(numeric_only=True)
    fig = _px().imshow(corr, text_auto=".2f", color_continuous_scale=DIVERGING, zmin=-1, zmax=1, aspect="auto")
    return _style(fig, "Correlation heatmap")


def _scatter(df, a, b, money=()):
    d = df[[a, b]].dropna()
    if len(d) > 3000:
        d = d.sample(3000, random_state=0)
    px, go = _px(), _go()
    fig = px.scatter(d, x=a, y=b, opacity=0.6)
    if len(d) > 2 and d[a].nunique() > 1:
        m, c = np.polyfit(d[a], d[b], 1)
        xs = np.array([d[a].min(), d[a].max()])
        fig.add_trace(go.Scatter(x=xs, y=m * xs + c, mode="lines", name="trend",
                                 line=dict(color="#B5523B", width=2)))
    return _cur(_style(fig, f"{b} vs {a}"), money, x=a, y=b)


def _group(df, c, n, many, money=()):
    px = _px()
    if not many:
        order = df.groupby(c)[n].median().sort_values(ascending=False).index
        fig = px.box(df, x=c, y=n, category_orders={c: list(order)})
        return _cur(_style(fig, f"{n} by {c}"), money, y=n)
    g = df.groupby(c)[n].agg(agg_for(n)).sort_values(ascending=False).head(10)
    fig = px.bar(x=g.index.astype(str), y=g.values, labels={"x": c, "y": f"{agg_for(n)} of {n}" + (" (₹)" if n in money else "")})
    return _cur(_style(fig, f"Top 10 {c} by {agg_for(n)} of {n}"), money, y=n)


def _bar(df, c):
    vc = df[c].astype(str).value_counts().head(10)
    fig = _px().bar(x=vc.values, y=vc.index, orientation="h", labels={"x": "Count", "y": c})
    fig.update_yaxes(autorange="reversed")
    return _style(fig, f"Top values of {c}")


def _donut(df, c):
    vc = df[c].astype(str).value_counts()
    fig = _px().pie(names=vc.index, values=vc.values, hole=0.45)
    return _style(fig, f"Share of {c}")


def _hist(df, n, money=()):
    fig = _px().histogram(df, x=n, nbins=30, marginal="box")
    return _cur(_style(fig, f"Distribution of {n}"), money, x=n)


def _geo(df, la, lo):
    d = df[[la, lo]].dropna()
    if len(d) > 2000:
        d = d.sample(2000, random_state=0)
    fig = _px().scatter_geo(d, lat=la, lon=lo, opacity=0.6)
    return _style(fig, "Geographic distribution")


# ---------- selection ----------
def select_charts(df, types, analysis, max_charts=8):
    num = cols_of(types, "numeric")
    cat = cols_of(types, "categorical", "boolean")
    money = set(analysis.get("money_cols", []))
    cands = []  # (score, kind, title, reason, builder)

    for i, t in enumerate(analysis.get("trends", [])[:3]):
        cands.append((0.92 - 0.04 * i, "line", f"{t['metric']} over time",
                      f"Date column + numeric metric -> line chart. Trend is {t['direction']} "
                      f"({t['pct_change_first_vs_last_third']:+.0f}% first vs last third).",
                      lambda t=t: _line(df, t["date"], t["metric"], money)))

    if len(num) >= 3:
        cands.append((0.85, "heatmap", "Correlation heatmap",
                      "Three or more numeric columns -> correlation heatmap to spot relationships at a glance.",
                      lambda: _heatmap(df, num[:12])))

    la, lo = cols_of(types, "latitude"), cols_of(types, "longitude")
    if la and lo:
        cands.append((0.8, "geo", "Geographic distribution", "Latitude/longitude columns detected -> map.",
                      lambda: _geo(df, la[0], lo[0])))

    for p in analysis.get("top_correlations", [])[:3]:
        cands.append((abs(p["r"]), "scatter", f"{p['b']} vs {p['a']}",
                      f"Numeric vs numeric -> scatter with trendline (correlation r={p['r']}).",
                      lambda p=p: _scatter(df, p["a"], p["b"], money)))

    for e in analysis.get("group_effects", [])[:3]:
        many = df[e["category"]].nunique() > 8
        cands.append((0.3 + e["variance_explained_pct"] / 100, "group", f"{e['metric']} by {e['category']}",
                      f"Categorical vs numeric -> {'ranked bar' if many else 'box plot'}; "
                      f"{e['category']} explains {e['variance_explained_pct']}% of the variance in {e['metric']}.",
                      lambda e=e, many=many: _group(df, e["category"], e["metric"], many, money)))

    bars = [c for c in cat if 3 <= df[c].nunique() <= 200][:2]
    for i, c in enumerate(bars):
        cands.append((0.5 - 0.02 * i, "bar", f"Top values of {c}",
                      "Single categorical column -> horizontal bar of top 10 values.",
                      lambda c=c: _bar(df, c)))

    for c in cat:
        if 2 <= df[c].nunique() <= 6:
            cands.append((0.45, "donut", f"Share of {c}",
                          "Few categories (<=6) forming a whole -> donut chart.", lambda c=c: _donut(df, c)))
            break

    by_skew = sorted(analysis.get("numeric_stats", {}).items(), key=lambda kv: -abs(kv[1]["skew"]))
    for n, st in by_skew[:2]:
        cands.append((0.3 + min(abs(st["skew"]), 2) / 10, "hist", f"Distribution of {n}",
                      f"Single numeric column -> histogram with box plot (skew {st['skew']:.2f}).",
                      lambda n=n: _hist(df, n, money)))

    cands.sort(key=lambda x: -x[0])
    used, picked = {}, []
    for score, kind, title, reason, build in cands:
        if used.get(kind, 0) >= KIND_CAP[kind]:
            continue
        used[kind] = used.get(kind, 0) + 1
        picked.append({"kind": kind, "title": title, "reason": reason, "score": round(score, 2), "build": build})
        if len(picked) >= max_charts:
            break
    return picked


def build_figures(picked):
    """Materialize Plotly figures (skips any chart that fails to build)."""
    out = []
    for c in picked:
        try:
            out.append({**{k: v for k, v in c.items() if k != "build"}, "fig": c["build"]()})
        except Exception as e:  # never let one chart break the report
            out.append({**{k: v for k, v in c.items() if k != "build"}, "fig": None, "error": str(e)})
    return [c for c in out if c["fig"] is not None]


def auto_chart(res: pd.DataFrame, money=()):
    """Pick a sensible chart for an arbitrary query result (used by chat tab)."""
    if res is None or res.shape[1] < 2 or len(res) < 2:
        return None
    px = _px()
    a, b = res.columns[0], res.columns[1]
    if not pd.api.types.is_numeric_dtype(res[b]):
        return None
    m = {c for c in (a, b) if is_money(c, money)}
    if pd.api.types.is_datetime64_any_dtype(res[a]):
        fig = px.line(res.sort_values(a), x=a, y=b, markers=True)
        return _cur(_style(fig, f"{b} over {a}"), m, y=b)
    if pd.api.types.is_numeric_dtype(res[a]):
        return _cur(_style(px.scatter(res, x=a, y=b), f"{b} vs {a}"), m, x=a, y=b)
    return _cur(_style(px.bar(res.head(25), x=a, y=b), f"{b} by {a}"), m, y=b)
