# Kora · Analyst Pipeline

*Messy data in. Clear answers out.*

Upload a messy dataset → **Clean → ETL → Analyze → auto-select charts → report → chat with your data.**
Everything is free and open source. No LLM is required (rule-based mode works out of the box).

👉 Use it here: https://koraanalystpipeline-hrqdct65fuhimbrwdkhuvk.streamlit.app/  


## Quick start
```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```
Click **"Try a sample dataset"** to see it work immediately.

CLI (no UI): `python -m pipeline.run mydata.csv --out report.html`

## Free LLM options (for narrative insights + chat)
| Option | Setup |
|---|---|
| Rule-based | Nothing. Default. |
| Ollama (local) | Install from ollama.com, `ollama pull llama3.2`, keep it running. Fully offline. |
| Groq | Free key at console.groq.com → paste in sidebar or set `GROQ_API_KEY`. |
| Gemini | Free key at aistudio.google.com/apikey. Local: copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` and add the key (or set `GEMINI_API_KEY`). Online: paste it in Streamlit Cloud → Settings → Secrets. Kora auto-selects Gemini when a key is found. |

Model names change; Kora's Gemini default is `gemini-3.5-flash` and it auto-falls back to other Flash models if a name is retired. You can also type any model in the sidebar. Never commit your API key (`.gitignore` already excludes `secrets.toml` and `.env`).
Only compact aggregate summaries go to the LLM (chat can optionally include 3 sample rows).

## Currency
Monetary columns (revenue, price, sales, cost, salary, etc., or any column that had a ₹/$/Rs/INR symbol) are detected automatically and shown in Indian Rupees: ₹ prefix on chart axes and Indian grouping in insights (₹12,34,567; ₹4.20 L; ₹2.50 Cr). Symbols like `Rs.`, `INR`, `₹`, `$` are stripped when cleaning. Values are labelled as rupees, not converted; if your data is in another currency, convert it first.

## Optional PDF export
`pip install weasyprint kaleido` (kaleido may need Chrome: `plotly_get_chrome`). HTML export always works.

## Pipeline
| Stage | File | What it does |
|---|---|---|
| Ingest | `pipeline/ingest.py` | CSV/TSV/Excel/JSON/Parquet, auto encoding + delimiter |
| Profile | `pipeline/profile.py` | Infers numeric / categorical / datetime / boolean / id / text / lat-lon |
| Clean | `pipeline/clean.py` | snake_case names, null tokens, dupes, `$1,200`→number, text dates, yes/no→bool, casing unification, imputation, IQR outlier flags, full log |
| ETL | `pipeline/transform.py` | Date parts, quartile buckets, log transforms, DuckDB rollups, CSV/Parquet export |
| Analyze | `pipeline/analyze.py` | Stats, correlations, variance explained by category, time trends |
| Charts | `pipeline/charts.py` | Rule-based selection (+ reason for each chart), ranked and capped for variety |
| Report | `pipeline/report.py`, `templates/report.html` | Jinja2 → HTML (+PDF) |
| Chat | `pipeline/chat.py` | LLM → read-only DuckDB SQL, validated and sandboxed, auto-chart |

## Deploy free
Push to GitHub → share.streamlit.io, or a Hugging Face Space (Streamlit SDK). Use Groq/Gemini there (Ollama needs a local machine).

## Extending
Add a chart rule in `charts.select_charts` (append a candidate tuple). Add a cleaning step in `clean.clean_data`.
