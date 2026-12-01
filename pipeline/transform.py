"""Stage 4 - ETL / Transform: feature engineering + DuckDB aggregations + exports."""
import io
import pandas as pd
from .profile import cols_of


def build_etl(df: pd.DataFrame, types: dict):
    """Return (etl_df, new_feature_names). Analysis uses the clean df; this enriched
    version is what you export for BI tools / ML."""
    out = df.copy()
    feats = []
    for c in cols_of(types, "datetime"):
        d = out[c].dt
        out[f"{c}_year"] = d.year
        out[f"{c}_quarter"] = d.quarter
        out[f"{c}_month"] = d.month
        out[f"{c}_weekday"] = d.day_name()
        out[f"{c}_is_weekend"] = d.dayofweek >= 5
        feats += [f"{c}_{x}" for x in ("year", "quarter", "month", "weekday", "is_weekend")]
    for c in cols_of(types, "numeric")[:6]:
        s = out[c]
        if s.nunique() >= 8:
            try:
                out[f"{c}_bucket"] = pd.qcut(s, 4, labels=["Q1 (low)", "Q2", "Q3", "Q4 (high)"],
                                             duplicates="drop").astype(str)
                feats.append(f"{c}_bucket")
            except ValueError:
                pass
        if s.min() >= 0 and s.skew() > 1:
            import numpy as np
            out[f"{c}_log1p"] = np.log1p(s)
            feats.append(f"{c}_log1p")
    return out, feats


def _q(name: str) -> str:
    return '"' + str(name).replace('"', '""') + '"'


def aggregates(df: pd.DataFrame, types: dict, max_tables: int = 4) -> dict:
    """DuckDB SQL rollups: per-category and per-month summaries. Returns {title: DataFrame}."""
    try:
        import duckdb
    except ImportError:
        return {}
    nums = cols_of(types, "numeric")[:3]
    cats = [c for c in cols_of(types, "categorical") if 2 <= df[c].nunique() <= 200][:2]
    dts = cols_of(types, "datetime")[:1]
    out = {}
    con = duckdb.connect(":memory:")
    con.register("t", df)
    try:
        for c in cats:
            if not nums:
                q = f"SELECT {_q(c)}, COUNT(*) AS rows FROM t GROUP BY 1 ORDER BY 2 DESC LIMIT 15"
            else:
                m = ", ".join(f"ROUND(AVG({_q(n)}),2) AS avg_{n}, ROUND(SUM({_q(n)}),2) AS sum_{n}"
                              for n in nums)
                q = (f"SELECT {_q(c)}, COUNT(*) AS rows, {m} FROM t "
                     f"GROUP BY 1 ORDER BY 2 DESC LIMIT 15")
            out[f"Summary by {c}"] = con.execute(q).df()
        for d in dts:
            if nums:
                m = ", ".join(f"ROUND(SUM({_q(n)}),2) AS sum_{n}" for n in nums)
                q = (f"SELECT date_trunc('month', {_q(d)}) AS month, COUNT(*) AS rows, {m} "
                     f"FROM t WHERE {_q(d)} IS NOT NULL GROUP BY 1 ORDER BY 1")
                out[f"Monthly summary ({d})"] = con.execute(q).df()
    except Exception:
        pass
    finally:
        con.close()
    return dict(list(out.items())[:max_tables])


def to_csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8")


def to_parquet_bytes(df: pd.DataFrame):
    try:
        buf = io.BytesIO()
        df.to_parquet(buf, index=False)
        return buf.getvalue()
    except Exception:
        return None
