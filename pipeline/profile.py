"""Stage 2 - Profile: infer a semantic type per column. This drives everything downstream."""
import re
import pandas as pd
from pandas.api import types as pdt

ID_HINT = re.compile(r"(^|_)(id|uuid|guid|key|sku|code|no|number|ref)$")
LAT = re.compile(r"^(lat|latitude)$")
LON = re.compile(r"^(lon|lng|long|longitude)$")


def infer_types(df: pd.DataFrame) -> dict:
    """Return {column: type}, type in numeric/categorical/datetime/boolean/text/id/
    latitude/longitude/constant."""
    types = {}
    for c in df.columns:
        s = df[c]
        nun = s.nunique(dropna=True)
        nn = s.dropna()
        if nun <= 1:
            types[c] = "constant"
        elif pdt.is_bool_dtype(s):
            types[c] = "boolean"
        elif pdt.is_datetime64_any_dtype(s):
            types[c] = "datetime"
        elif pdt.is_numeric_dtype(s):
            ratio = nun / max(len(nn), 1)
            is_int = bool((nn % 1 == 0).all())
            if LAT.match(c) and nn.between(-90, 90).all():
                types[c] = "latitude"
            elif LON.match(c) and nn.between(-180, 180).all():
                types[c] = "longitude"
            elif nun == 2:
                types[c] = "boolean"
            elif is_int and ratio > 0.95 and (ID_HINT.search(c) or nn.is_monotonic_increasing):
                types[c] = "id"
            elif ID_HINT.search(c) and ratio > 0.9:
                types[c] = "id"
            elif is_int and nun <= 8:
                types[c] = "categorical"      # e.g. ratings 1-5
            else:
                types[c] = "numeric"
        else:
            sv = nn.astype(str)
            ratio = nun / max(len(sv), 1)
            avg = sv.str.len().mean()
            if ratio > 0.9 and ID_HINT.search(c):
                types[c] = "id"
            elif avg > 40:
                types[c] = "text"
            elif nun <= 50 or (ratio < 0.2 and nun <= 200):
                types[c] = "categorical"
            elif ratio > 0.9 and avg <= 20:
                types[c] = "id"
            else:
                types[c] = "text"
    return types


def cols_of(types: dict, *kinds) -> list:
    return [c for c, t in types.items() if t in kinds]


def profile_table(df: pd.DataFrame, types: dict, money=()) -> pd.DataFrame:
    rows = []
    for c in df.columns:
        s = df[c]
        ex = s.dropna().iloc[0] if s.notna().any() else ""
        rows.append({
            "column": c, "type": types.get(c, "?"), "unit": "₹" if c in money else "", "dtype": str(s.dtype),
            "non_null": int(s.notna().sum()),
            "missing_%": round(float(s.isna().mean() * 100), 1),
            "unique": int(s.nunique(dropna=True)), "example": str(ex)[:40],
        })
    return pd.DataFrame(rows)


def raw_stats(df: pd.DataFrame) -> dict:
    cells = df.shape[0] * df.shape[1]
    miss = int(df.isna().sum().sum())
    try:
        dups = int(df.duplicated().sum())
    except TypeError:
        dups = 0
    return {"rows": len(df), "columns": df.shape[1], "missing_cells": miss,
            "missing_pct": round(100 * miss / cells, 2) if cells else 0.0,
            "duplicate_rows": dups}
