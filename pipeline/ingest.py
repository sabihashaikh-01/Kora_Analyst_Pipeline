"""Stage 1 - Ingest: read CSV / TSV / Excel / JSON / Parquet with auto-detection."""
import io
import pandas as pd

try:
    import chardet
except ImportError:  # optional
    chardet = None


def _detect_encoding(raw: bytes) -> str:
    if chardet:
        enc = chardet.detect(raw[:200_000]).get("encoding")
        if enc:
            return enc
    return "utf-8"


def load_file(file_bytes: bytes, filename: str) -> pd.DataFrame:
    name = filename.lower()
    buf = io.BytesIO(file_bytes)

    if name.endswith((".xlsx", ".xlsm", ".xls")):
        return pd.read_excel(buf)
    if name.endswith(".parquet"):
        return pd.read_parquet(buf)
    if name.endswith(".json"):
        try:
            return pd.read_json(buf)
        except ValueError:
            buf.seek(0)
            return pd.read_json(buf, lines=True)

    # CSV / TSV / TXT: sniff delimiter + encoding
    enc = _detect_encoding(file_bytes)
    for encoding in (enc, "utf-8", "latin-1"):
        try:
            buf.seek(0)
            return pd.read_csv(buf, sep=None, engine="python", encoding=encoding,
                               on_bad_lines="skip")
        except (UnicodeDecodeError, LookupError):
            continue
    raise ValueError("Could not read this file. Supported: CSV, TSV, XLSX, JSON, Parquet.")
