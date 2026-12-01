"""Chat with your data: the LLM writes DuckDB SQL, we validate + run it in a locked-down sandbox."""
import re
import pandas as pd
from . import llm

FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|create|alter|attach|detach|copy|export|import|install|load|pragma|"
    r"call|set|read_csv|read_parquet|read_json|read_text|read_blob|glob|parquet_scan|csv_scan|"
    r"httpfs|truncate|vacuum|checkpoint)\b", re.I)


def is_safe_sql(sql: str):
    s = sql.strip().rstrip(";").strip()
    if not s:
        return False, "Empty query."
    stripped = re.sub(r"'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\"", "", s)  # ignore literals/identifiers
    if ";" in stripped:
        return False, "Only a single statement is allowed."
    if not re.match(r"^(select|with)\b", stripped, re.I):
        return False, "Only SELECT queries are allowed."
    bad = FORBIDDEN.search(stripped)
    if bad:
        return False, f"Keyword '{bad.group(0)}' is not allowed."
    return True, s


def run_sql(df: pd.DataFrame, sql: str, max_rows: int = 500) -> pd.DataFrame:
    import duckdb
    ok, s = is_safe_sql(sql)
    if not ok:
        raise ValueError(s)
    con = duckdb.connect(":memory:")
    try:
        con.register("data", df)
        for stmt in ("SET enable_external_access=false", "SET lock_configuration=true"):
            try:
                con.execute(stmt)
            except Exception:
                pass
        return con.execute(f"SELECT * FROM ({s}) AS q LIMIT {int(max_rows)}").df()
    finally:
        con.close()


def _schema(df, types, include_samples):
    lines = ["Table `data` (DuckDB SQL) with columns:"]
    for c in df.columns:
        lines.append(f"- {c} ({df[c].dtype}, {types.get(c, '?')})")
    if include_samples:
        lines.append("\nSample rows:\n" + df.head(3).to_csv(index=False))
    return "\n".join(lines)


def _extract_sql(text: str) -> str:
    m = re.search(r"```(?:sql)?\s*(.*?)```", text, re.S | re.I)
    return (m.group(1) if m else text).strip()


def ask(question, df, types, cfg, history=None, include_samples=False, money=()):
    """Returns dict(sql, result, error, answer)."""
    provider = cfg.get("provider")
    if provider in (None, llm.RULE_BASED):
        return {"error": "Pick an LLM provider (Ollama, Groq or Gemini) in the sidebar to use chat."}
    kw = dict(model=cfg.get("model", ""), api_key=cfg.get("api_key", ""),
              ollama_url=cfg.get("ollama_url", "http://localhost:11434"))
    system = ("You translate questions into a single DuckDB SQL SELECT query over the table `data`. "
              "Reply with ONLY the SQL in a ```sql block. Quote column names with double quotes if needed. "
              "Never modify data. Prefer aggregated, readable results with clear aliases and ORDER BY.")
    base = _schema(df, types, include_samples)
    if money:
        base += "\nMonetary columns (Indian Rupees, ₹): " + ", ".join(money)
    ctx = ""
    if history:
        ctx = "Previous questions: " + " | ".join(history[-3:]) + "\n"
    prompt = f"{base}\n\n{ctx}Question: {question}"
    sql, err = "", None
    for attempt in range(2):
        try:
            sql = _extract_sql(llm.call_llm(provider, prompt, system=system, **kw))
            res = run_sql(df, sql)
            break
        except Exception as e:
            err = str(e)
            prompt = (f"{base}\n\nQuestion: {question}\n\nYour previous SQL:\n{sql}\n"
                      f"failed with: {err}\nReturn a corrected query.")
    else:
        return {"sql": sql, "error": err}
    answer = ""
    try:
        answer = llm.call_llm(
            provider, f"Question: {question}\nSQL result (first rows):\n{res.head(20).to_csv(index=False)}\n"
            "Answer the question in 1-3 plain sentences using only this result. Money is in Indian Rupees: write it with ₹, never $.", **kw)
    except Exception:
        pass
    return {"sql": sql, "result": res, "answer": answer, "error": None}
