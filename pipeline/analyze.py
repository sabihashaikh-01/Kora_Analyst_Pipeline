"""Stage 5 - Analyze: stats, correlations, group effects, trends. Output is JSON-friendly."""
import re
import numpy as np
import pandas as pd
from .profile import cols_of
from .fmt import money_columns

SUM_HINT = re.compile(r"(sales|revenue|amount|qty|quantity|count|total|profit|cost|spend|units|orders)")


def agg_for(col: str) -> str:
    return "sum" if SUM_HINT.search(col) else "mean"


def time_series(df, dt_col, num_col):
    """Aggregate num_col over time at an automatically chosen granularity."""
    d = df[[dt_col, num_col]].dropna()
    if d[dt_col].nunique() < 6:
        return None
    span = (d[dt_col].max() - d[dt_col].min()).days
    p = "D" if span <= 60 else "W" if span <= 450 else "M" if span <= 365 * 6 else "Y"
    g = d.groupby(d[dt_col].dt.to_period(p))[num_col].agg(agg_for(num_col))
    g.index = g.index.to_timestamp()
    if len(g) < 4:
        return None
    return g, p


def eta_squared(df, cat, num):
    """Share of variance in `num` explained by `cat` (0..1)."""
    d = df[[cat, num]].dropna()
    vc = d[cat].value_counts()
    keep = vc[vc >= 3].index[:15]
    d = d[d[cat].isin(keep)]
    if d[cat].nunique() < 2 or len(d) < 10:
        return None
    grand = d[num].mean()
    g = d.groupby(cat)[num].agg(["mean", "count"])
    ssb = float((g["count"] * (g["mean"] - grand) ** 2).sum())
    sst = float(((d[num] - grand) ** 2).sum())
    if sst == 0:
        return None
    return ssb / sst, g


def analyze(df: pd.DataFrame, types: dict, info: dict | None = None) -> dict:
    num = cols_of(types, "numeric")
    cat = cols_of(types, "categorical", "boolean")
    dts = cols_of(types, "datetime")
    out = {"money_cols": money_columns(types, info)}

    type_counts = pd.Series(types).value_counts().to_dict()
    out["overview"] = {
        "rows": int(len(df)), "columns": int(df.shape[1]), "column_types": type_counts,
        "date_ranges": {c: [str(df[c].min().date()), str(df[c].max().date())] for c in dts},
    }

    # numeric descriptive stats
    stats = {}
    for c in num:
        s = df[c].dropna()
        if s.empty:
            continue
        stats[c] = {"mean": float(s.mean()), "median": float(s.median()), "std": float(s.std() or 0),
                    "min": float(s.min()), "max": float(s.max()),
                    "skew": float(s.skew()) if len(s) > 2 else 0.0}
    out["numeric_stats"] = stats

    # correlations
    pairs, corr = [], None
    if len(num) >= 2:
        corr = df[num].corr(numeric_only=True)
        for i, a in enumerate(num):
            for b in num[i + 1:]:
                r = corr.loc[a, b]
                if pd.notna(r) and abs(r) >= 0.3:
                    pairs.append({"a": a, "b": b, "r": round(float(r), 3)})
        pairs.sort(key=lambda x: -abs(x["r"]))
    out["top_correlations"] = pairs[:10]
    out["corr_matrix"] = corr

    # categorical summaries
    out["categorical_summary"] = {
        c: {str(k): round(float(v) * 100, 1)
            for k, v in df[c].value_counts(normalize=True).head(5).items()}
        for c in cat}

    # which categories drive which numeric metrics
    effects = []
    for c in cat[:6]:
        for n in num[:8]:
            res = eta_squared(df, c, n)
            if res is None:
                continue
            eta, g = res
            if eta >= 0.03:
                effects.append({
                    "category": c, "metric": n, "variance_explained_pct": round(eta * 100, 1),
                    "top_group": str(g["mean"].idxmax()), "top_mean": round(float(g["mean"].max()), 2),
                    "bottom_group": str(g["mean"].idxmin()), "bottom_mean": round(float(g["mean"].min()), 2)})
    effects.sort(key=lambda x: -x["variance_explained_pct"])
    out["group_effects"] = effects[:10]

    # trends over time
    trends = []
    ranked = sorted(num, key=lambda n: -(df[n].std() / abs(df[n].mean()) if df[n].mean() else 0))[:4]
    for d in dts[:2]:
        for n in ranked:
            res = time_series(df, d, n)
            if res is None:
                continue
            g, p = res
            k = max(len(g) // 3, 1)
            first, last = g.iloc[:k].mean(), g.iloc[-k:].mean()
            pct = float((last - first) / abs(first) * 100) if first else 0.0
            slope = np.polyfit(np.arange(len(g)), g.values, 1)[0]
            rel = slope * (len(g) - 1) / (abs(g.mean()) or 1)
            direction = "flat" if abs(rel) < 0.05 else ("rising" if rel > 0 else "falling")
            trends.append({"date": d, "metric": n, "agg": agg_for(n),
                           "granularity": {"D": "daily", "W": "weekly", "M": "monthly", "Y": "yearly"}[p],
                           "direction": direction, "pct_change_first_vs_last_third": round(pct, 1),
                           "peak_period": str(g.idxmax().date()), "peak_value": round(float(g.max()), 2)})
    trends.sort(key=lambda x: -abs(x["pct_change_first_vs_last_third"]))
    out["trends"] = trends[:6]
    return out
