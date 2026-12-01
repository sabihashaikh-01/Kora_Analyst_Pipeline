"""Stage 3 - Clean. Every change is recorded in a human-readable log."""
import re
import warnings
import numpy as np
import pandas as pd
from pandas.api import types as pdt

NULL_TOKENS = {"", "na", "n/a", "nan", "null", "none", "nil", "-", "--", "?",
               "missing", "#n/a", "undefined"}
BOOL_MAP = {"yes": True, "no": False, "y": True, "n": False,
            "true": True, "false": False, "t": True, "f": False}
ID_NAME = re.compile(r"(^|_)(id|uuid|guid|key|sku|ref)$")


def _text_cols(df):
    return [c for c in df.columns if pdt.is_object_dtype(df[c]) or pdt.is_string_dtype(df[c])]


def _snake(name) -> str:
    s = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", str(name).strip())
    s = re.sub(r"[^0-9a-zA-Z]+", "_", s).strip("_").lower()
    return s or "column"


def _standardize_columns(df, log):
    new, seen = [], {}
    for c in df.columns:
        n = _snake(c)
        if n[0].isdigit():
            n = "col_" + n
        if n in seen:
            seen[n] += 1
            n = f"{n}_{seen[n]}"
        else:
            seen[n] = 0
        new.append(n)
    changed = sum(o != n for o, n in zip(df.columns, new))
    if changed:
        log.append(f"Standardized {changed} column name(s) to snake_case.")
    df.columns = new


def _normalize_strings(df, log):
    total_null = 0
    for c in _text_cols(df):
        s = df[c].astype("string").str.strip().str.replace(r"\s+", " ", regex=True)
        is_null = s.str.lower().isin(NULL_TOKENS) & s.notna()
        total_null += int(is_null.sum())
        s = s.mask(s.str.lower().isin(NULL_TOKENS))
        df[c] = s.astype(object).where(s.notna(), np.nan)
    if total_null:
        log.append(f"Converted {total_null} placeholder value(s) (e.g. 'N/A', '-', 'null') to missing.")


def _to_dt(s):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            return pd.to_datetime(s, errors="coerce", format="mixed")
        except (TypeError, ValueError):
            return pd.to_datetime(s, errors="coerce")


def _coerce_types(df, log, cur):
    for c in df.columns:
        s = df[c]
        if not (pdt.is_object_dtype(s) or pdt.is_string_dtype(s)):
            continue
        nn = s.dropna().astype(str)
        if nn.empty:
            continue
        low = nn.str.lower()

        # booleans (yes/no, true/false)
        if low.isin(BOOL_MAP).all() and low.nunique() >= 2:
            df[c] = s.astype(str).str.lower().map(BOOL_MAP).where(s.notna()).astype("boolean")
            log.append(f"'{c}': converted yes/no style text to boolean.")
            continue

        # numbers stored as text ($1,200  /  45%  /  (300))
        if nn.str.match(r"^0\d+").mean() <= 0.05:
            had_cur = bool(s.astype(str).str.contains(r"[\$€£₹¥]|(?i:\brs\b\.?|\binr\b)", regex=True)[s.notna()].any())
            cleaned = s.astype(str).str.replace(r"(?i)(?:\brs\b\.?|\binr\b)\s*", "", regex=True)
            cleaned = cleaned.str.replace(r"[\$€£₹¥\s,]", "", regex=True)
            had_pct = bool(cleaned.str.endswith("%")[s.notna()].any())
            cleaned = cleaned.str.rstrip("%").str.replace(r"^\((.*)\)$", r"-\1", regex=True)
            num = pd.to_numeric(cleaned.where(s.notna()), errors="coerce")
            ok = num.notna().sum() / s.notna().sum()
            if ok >= 0.9:
                bad = int(s.notna().sum() - num.notna().sum())
                df[c] = num
                extra = f" ({bad} unparseable value(s) set to missing)" if bad else ""
                pct = " (percent sign removed)" if had_pct else ""
                log.append(f"'{c}': converted text to numeric{pct}{extra}.")
                if had_cur:
                    cur.append(c)
                    log.append(f"'{c}': currency symbols removed; amounts treated as Indian Rupees (₹).")
                continue

        # dates stored as text
        if (nn.str.len().mean() <= 32 and nn.str.contains(r"\d").mean() >= 0.9
                and nn.str.contains(r"[-/:.]|[A-Za-z]{3}").mean() >= 0.9):
            probe = nn.head(200)
            if _to_dt(probe).notna().mean() >= 0.85:
                dt = _to_dt(s)
                if dt.notna().sum() / s.notna().sum() >= 0.85:
                    bad = int(s.notna().sum() - dt.notna().sum())
                    df[c] = dt
                    extra = f" ({bad} unparseable value(s) set to missing)" if bad else ""
                    log.append(f"'{c}': parsed text as dates{extra}.")


def _normalize_categories(df, log):
    n = len(df)
    fixed = []
    for c in _text_cols(df):
        nn = df[c].dropna()
        k = nn.nunique()
        if k == 0 or k > min(100, max(20, 0.3 * n)):
            continue
        nn = nn.astype(str)
        key = nn.str.lower().str.replace(r"[^a-z0-9]+", " ", regex=True).str.strip()
        tmp = pd.DataFrame({"o": nn, "k": key})
        best = tmp.groupby("k")["o"].agg(lambda x: x.value_counts().index[0])
        mapped = tmp["k"].map(best)
        changed = int((mapped != tmp["o"]).sum())
        if changed:
            df.loc[nn.index, c] = mapped
            fixed.append(f"{c} ({changed})")
    if fixed:
        log.append("Unified inconsistent spelling/casing in: " + ", ".join(fixed) + ".")


def _impute(df, log):
    imputed = {}
    n = len(df)
    for c in df.columns:
        s = df[c]
        miss = int(s.isna().sum())
        if miss == 0:
            continue
        if ID_NAME.search(c):
            log.append(f"'{c}': {miss} missing ID value(s) left as-is.")
            continue
        if pdt.is_datetime64_any_dtype(s):
            log.append(f"'{c}': {miss} missing date(s) left as-is (not guessed).")
            continue
        if pdt.is_bool_dtype(s):
            mode = s.mode(dropna=True)
            if len(mode):
                df[c] = s.fillna(mode.iloc[0]).astype(bool)
                log.append(f"'{c}': filled {miss} missing with most common value ({mode.iloc[0]}).")
                imputed[c] = miss
            continue
        if pdt.is_numeric_dtype(s):
            med = s.median()
            if (s.dropna() % 1 == 0).all():
                med = round(med)
            df[c] = s.fillna(med)
            if (df[c] % 1 == 0).all():
                df[c] = df[c].astype("int64")
            log.append(f"'{c}': filled {miss} missing with median ({med:g}).")
            imputed[c] = miss
        else:
            if miss / n > 0.3 or s.mode(dropna=True).empty:
                df[c] = s.fillna("Unknown")
                log.append(f"'{c}': filled {miss} missing with 'Unknown' (too many gaps to guess).")
            else:
                mode = s.mode(dropna=True).iloc[0]
                df[c] = s.fillna(mode)
                log.append(f"'{c}': filled {miss} missing with most common value ('{mode}').")
            imputed[c] = miss
    return imputed


def _tidy_dtypes(df):
    for c in df.columns:
        s = df[c]
        if pdt.is_float_dtype(s) and s.notna().all() and (s % 1 == 0).all():
            df[c] = s.astype("int64")
        elif str(s.dtype) == "boolean" and s.notna().all():
            df[c] = s.astype(bool)


def _outliers(df):
    out = {}
    for c in df.select_dtypes(include="number").columns:
        s = df[c].dropna()
        if s.nunique() < 8 or ID_NAME.search(c):
            continue
        q1, q3 = s.quantile([0.25, 0.75])
        iqr = q3 - q1
        if iqr == 0:
            continue
        lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        cnt = int(((s < lo) | (s > hi)).sum())
        if cnt:
            out[c] = {"count": cnt, "pct": round(100 * cnt / len(s), 2),
                      "lower": float(lo), "upper": float(hi)}
    return out


def clean_data(raw: pd.DataFrame, missing_threshold: float = 0.6):
    """Returns (clean_df, info). `info['log']` lists every action taken."""
    df = raw.copy()
    log = []
    info = {"rows_before": len(df), "cols_before": df.shape[1],
            "missing_before": int(df.isna().sum().sum())}

    _standardize_columns(df, log)
    _normalize_strings(df, log)

    # drop fully-empty rows/cols and columns that are mostly empty
    n0 = len(df)
    df = df.dropna(how="all")
    if len(df) < n0:
        log.append(f"Dropped {n0 - len(df)} completely empty row(s).")
    dropped = []
    for c in list(df.columns):
        frac = df[c].isna().mean()
        if frac == 1.0 or frac > missing_threshold:
            dropped.append(c)
            log.append(f"Dropped column '{c}' ({frac:.0%} missing).")
    df = df.drop(columns=dropped)

    n0 = len(df)
    df = df.drop_duplicates()
    info["duplicates_removed"] = n0 - len(df)
    if n0 - len(df):
        log.append(f"Removed {n0 - len(df)} duplicate row(s).")

    cur = []
    _coerce_types(df, log, cur)
    _normalize_categories(df, log)
    imputed = _impute(df, log)
    _tidy_dtypes(df)
    df = df.reset_index(drop=True)

    info.update({
        "log": log, "currency_columns": cur, "dropped_columns": dropped, "imputed": imputed,
        "outliers": _outliers(df),
        "rows_after": len(df), "cols_after": df.shape[1],
        "missing_after": int(df.isna().sum().sum()),
    })
    if info["outliers"]:
        log.append("Flagged (not removed) outliers via IQR rule in: " +
                   ", ".join(f"{c} ({v['count']})" for c, v in info["outliers"].items()) + ".")
    if not log:
        log.append("Data was already clean - no changes needed.")
    return df, info
