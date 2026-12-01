"""Kora - Analyst Pipeline (Streamlit UI).   Run:  streamlit run app.py"""
import hashlib
import os
import pandas as pd
import streamlit as st

from pipeline import llm, chat
from pipeline.ingest import load_file
from pipeline.run import run_pipeline
from pipeline.report import render_report, render_pdf
from pipeline.sample import make_messy_sample
from pipeline.transform import to_csv_bytes, to_parquet_bytes
from pipeline.charts import auto_chart

st.set_page_config(page_title="Kora · Analyst Pipeline", page_icon="◾", layout="centered")
st.markdown("""
<style>
  #MainMenu, footer, [data-testid="stToolbar"] { visibility: hidden; }
  .block-container { max-width: 1040px; padding-top: 3rem; padding-bottom: 5rem; }
  h1 { font-weight: 600; letter-spacing: -0.02em; font-size: 1.9rem; margin-bottom: .1rem; }
  h2, h3, h4 { font-weight: 600; letter-spacing: -0.01em; }
  [data-testid="stCaptionContainer"] { color: #6B6B66; }
  [data-testid="stMetric"] { background: transparent; border-top: 1px solid #E4E1DA; padding-top: .6rem; }
  [data-testid="stMetricLabel"] { color: #6B6B66; font-size: .8rem; }
  [data-testid="stMetricValue"] { font-weight: 600; font-size: 1.6rem; }
  .stButton > button, .stDownloadButton > button { border-radius: 6px; border: 1px solid #D9D6CF;
      background: #FAFAF8; color: #1A1A1A; box-shadow: none; }
  .stButton > button:hover, .stDownloadButton > button:hover { border-color: #2F5D50; color: #2F5D50; }
  .stTabs [data-baseweb="tab-list"] { gap: 1.4rem; border-bottom: 1px solid #E4E1DA; }
  .stTabs [data-baseweb="tab"] { padding: .5rem 0; background: transparent; }
  [data-testid="stFileUploaderDropzone"] { background: #F4F2EC; border: 1px dashed #CFCBC2; border-radius: 8px; }
  [data-testid="stSidebar"] { border-right: 1px solid #E4E1DA; }
  hr { border-color: #E4E1DA; }
</style>
""", unsafe_allow_html=True)
st.title("Kora")
st.caption("Analyst Pipeline · Messy data in. Clear answers out.")

# ---------------- sidebar ----------------
def _secret(name):
    """Key from environment or Streamlit secrets (never hard-code keys in the repo)."""
    v = os.getenv(name, "")
    if not v:
        try:
            v = st.secrets.get(name, "")
        except Exception:
            v = ""
    return v


with st.sidebar:
    st.header("Settings")
    _has_gemini = bool(_secret("GEMINI_API_KEY"))
    provider = st.selectbox("Insights / chat engine", llm.PROVIDERS,
                            index=llm.PROVIDERS.index(llm.GEMINI) if _has_gemini else 0)
    model = api_key = ""
    ollama_url = "http://localhost:11434"
    if provider != llm.RULE_BASED:
        model = st.text_input("Model", llm.DEFAULT_MODELS[provider])
        if provider == llm.OLLAMA:
            ollama_url = st.text_input("Ollama URL", ollama_url)
            st.caption("Run `ollama pull " + (model or "llama3.2") + "` once, then keep Ollama running.")
        else:
            env = llm.ENV_KEYS[provider]
            preset = _secret(env)
            api_key = st.text_input("API key", type="password", value=preset,
                                    help=f"Or set {env} as an environment variable / Streamlit secret.")
            if preset and api_key == preset:
                st.caption(f"Key loaded from {env}.")
            if st.button("Test connection"):
                try:
                    llm.call_llm(provider, "Reply with the single word: ok", model=model, api_key=api_key)
                    st.success("Connected.")
                except Exception as e:
                    st.error(str(e))
        st.caption("Only compact aggregate summaries are sent to the model, never your full data.")
    max_charts = st.slider("Max charts", 4, 12, 8)
    miss_thr = st.slider("Drop columns with more than X% missing", 30, 95, 60)
    send_samples = st.checkbox("Let chat see 3 sample rows", value=(provider == llm.OLLAMA),
                               help="Improves SQL accuracy; sends 3 real rows to the LLM. Off by default for cloud APIs.")

cfg = dict(provider=provider, model=model, api_key=api_key, ollama_url=ollama_url,
           max_charts=max_charts, missing_threshold=miss_thr / 100)

# ---------------- input ----------------
S = st.session_state
up = st.file_uploader("Upload CSV, TSV, Excel, JSON or Parquet", type=["csv", "tsv", "txt", "xlsx", "xls", "json", "parquet"])
if st.button("Try a sample dataset"):
    S.raw, S.name, S.result, S.chat = make_messy_sample(), "sample_messy_sales.csv", None, []
if up is not None:
    data = up.getvalue()
    key = hashlib.md5(data).hexdigest()
    if S.get("file_key") != key:
        try:
            S.raw, S.name, S.file_key, S.result, S.chat = load_file(data, up.name), up.name, key, None, []
        except Exception as e:
            st.error(f"Could not read file: {e}")
            st.stop()

if S.get("raw") is None:
    st.info("Upload a file or click the sample button to begin.")
    st.stop()

if S.get("result") is None or st.button("Re-run with current settings"):
    bar = st.progress(0.0, text="Starting...")
    S.result = run_pipeline(S.raw, cfg, progress=lambda p, m: bar.progress(p, text=m))
    S.pop("report_html", None)
    S.pop("pdf", None)
    bar.empty()

R = S.result
info, an = R["clean_info"], R["analysis"]

tabs = st.tabs(["Overview", "Cleaning", "Analysis", "Charts", "Report & export", "Chat"])

# ---- Overview
with tabs[0]:
    c = st.columns(5)
    c[0].metric("Rows", f"{info['rows_after']:,}", f"{info['rows_after'] - info['rows_before']:,}")
    c[1].metric("Columns", info["cols_after"], info["cols_after"] - info["cols_before"])
    c[2].metric("Duplicates removed", info.get("duplicates_removed", 0))
    c[3].metric("Missing cells", f"{info['missing_after']:,}", f"{info['missing_after'] - info['missing_before']:,}")
    c[4].metric("Outlier columns", len(info["outliers"]))
    if an.get("money_cols"):
        st.caption("Monetary columns shown in Indian Rupees (₹): " + ", ".join(an["money_cols"]))
    if R["llm_error"]:
        st.warning(f"LLM unavailable, showing rule-based insights instead. Reason: {R['llm_error']}")
    st.caption(f"Insights engine: {R['engine']}")
    st.markdown(R["insights"])
    st.subheader("Detected column types")
    st.dataframe(R["profile"])

# ---- Cleaning
with tabs[1]:
    st.subheader("Cleaning log")
    for line in info["log"]:
        st.markdown(f"- {line}")
    if info["outliers"]:
        st.subheader("Outliers flagged (IQR, not removed)")
        st.dataframe(pd.DataFrame(info["outliers"]).T)
    a, b = st.columns(2)
    a.markdown("**Raw (first 50 rows)**")
    a.dataframe(R["raw"].head(50))
    b.markdown("**Clean (first 50 rows)**")
    b.dataframe(R["clean"].head(50))

# ---- Analysis
with tabs[2]:
    if an["numeric_stats"]:
        st.subheader("Numeric summary")
        st.dataframe(pd.DataFrame(an["numeric_stats"]).T.round(2))
    for title, rows in [("Top correlations", an["top_correlations"]),
                        ("Categories that drive metrics", an["group_effects"]),
                        ("Trends over time", an["trends"])]:
        if rows:
            st.subheader(title)
            st.dataframe(pd.DataFrame(rows))
    if R["aggregates"]:
        st.subheader("SQL aggregations (DuckDB)")
        for t, d in R["aggregates"].items():
            st.markdown(f"**{t}**")
            st.dataframe(d)
    st.subheader("ETL features added for export")
    st.write(", ".join(R["features"]) or "None")

# ---- Charts
with tabs[3]:
    if not R["charts"]:
        st.info("No charts could be generated (is plotly installed?).")
    for i, ch in enumerate(R["charts"]):
        st.markdown(f"#### {ch['title']}")
        st.caption("Why this chart: " + ch["reason"])
        st.plotly_chart(ch["fig"], key=f"chart_{i}")

# ---- Report & export
with tabs[4]:
    if "report_html" not in S:
        S.report_html = render_report(R)
    base = os.path.splitext(S.name)[0]
    c1, c2, c3 = st.columns(3)
    c1.download_button("HTML report (interactive)", S.report_html, f"{base}_report.html", "text/html")
    c2.download_button("Cleaned + ETL data (CSV)", to_csv_bytes(R["etl"]), f"{base}_cleaned.csv", "text/csv")
    pq = to_parquet_bytes(R["etl"])
    if pq:
        c3.download_button("Cleaned + ETL data (Parquet)", pq, f"{base}_cleaned.parquet")
    st.divider()
    if st.button("Build PDF (needs weasyprint + kaleido)"):
        with st.spinner("Rendering PDF..."):
            S.pdf, err = render_pdf(R)
        if err:
            st.error(err)
    if S.get("pdf"):
        st.download_button("Download PDF", S.pdf, f"{base}_report.pdf", "application/pdf")
    st.components.v1.html(S.report_html, height=700, scrolling=True)

# ---- Chat
with tabs[5]:
    st.caption("Ask questions in plain English. The LLM writes a read-only DuckDB SQL query that runs in a locked-down "
               "sandbox against the cleaned table `data`.")
    S.setdefault("chat", [])
    for i, m in enumerate(S.chat):
        with st.chat_message(m["role"]):
            st.markdown(m["content"])
            if m.get("sql"):
                with st.expander("SQL"):
                    st.code(m["sql"], language="sql")
            if m.get("result") is not None:
                st.dataframe(m["result"])
                fig = m.get("fig")
                if fig is not None:
                    st.plotly_chart(fig, key=f"chat_fig_{i}")
    q = st.chat_input("e.g. Which region had the highest revenue last year?")
    if q:
        S.chat.append({"role": "user", "content": q})
        with st.spinner("Thinking..."):
            out = chat.ask(q, R["clean"], R["types"], cfg,
                           history=[m["content"] for m in S.chat if m["role"] == "user"][:-1],
                           include_samples=send_samples, money=an.get("money_cols", []))
        if out.get("error"):
            S.chat.append({"role": "assistant", "content": out["error"], "sql": out.get("sql")})
        else:
            try:
                fig = auto_chart(out["result"], an.get("money_cols", []))
            except Exception:
                fig = None
            S.chat.append({"role": "assistant", "content": out.get("answer") or "Here is the result:",
                           "sql": out["sql"], "result": out["result"], "fig": fig})
        st.rerun()

    with st.expander("Or run your own SQL"):
        sql = st.text_area("SELECT ... FROM data", "SELECT * FROM data LIMIT 10")
        if st.button("Run SQL"):
            try:
                st.dataframe(chat.run_sql(R["clean"], sql))
            except Exception as e:
                st.error(str(e))
