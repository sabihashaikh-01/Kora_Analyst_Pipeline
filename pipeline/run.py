"""Orchestrator: Ingest -> Profile -> Clean -> ETL -> Analyze -> Charts -> Insights.
Also usable from the command line:  python -m pipeline.run data.csv --out report.html"""
import argparse
from . import llm
from .clean import clean_data
from .profile import infer_types, profile_table, raw_stats
from .transform import build_etl, aggregates
from .analyze import analyze
from .charts import select_charts, build_figures
from .insights import generate_insights
from .fmt import money_columns

DEFAULTS = dict(missing_threshold=0.6, max_charts=8, provider=llm.RULE_BASED, model="",
                api_key="", ollama_url="http://localhost:11434")


def run_pipeline(raw, cfg=None, progress=None):
    cfg = {**DEFAULTS, **(cfg or {})}

    def step(p, msg):
        if progress:
            progress(p, msg)

    step(0.05, "Profiling raw data...")
    before = raw_stats(raw)
    step(0.2, "Cleaning...")
    clean_df, info = clean_data(raw, cfg["missing_threshold"])
    types = infer_types(clean_df)
    money = money_columns(types, info)
    profile_df = profile_table(clean_df, types, money)
    step(0.4, "ETL: feature engineering + SQL aggregations...")
    etl_df, features = build_etl(clean_df, types)
    aggs = aggregates(clean_df, types)
    step(0.55, "Analyzing...")
    analysis = analyze(clean_df, types, info)
    step(0.7, "Choosing charts...")
    picked = select_charts(clean_df, types, analysis, cfg["max_charts"])
    charts = build_figures(picked)
    step(0.88, "Writing insights...")
    insights, llm_error, engine = generate_insights(analysis, info, types, cfg)
    step(1.0, "Done")
    return dict(raw=raw, clean=clean_df, etl=etl_df, features=features, types=types,
                profile=profile_df, before=before, clean_info=info, analysis=analysis,
                aggregates=aggs, charts=charts, insights=insights, llm_error=llm_error,
                engine=engine, cfg=cfg)


if __name__ == "__main__":
    from .ingest import load_file
    from .report import render_report
    ap = argparse.ArgumentParser(description="Kora - Analyst Pipeline")
    ap.add_argument("file")
    ap.add_argument("--out", default="report.html")
    ap.add_argument("--clean-csv", default="cleaned_data.csv")
    ap.add_argument("--provider", default=llm.RULE_BASED, choices=llm.PROVIDERS)
    ap.add_argument("--model", default="")
    ap.add_argument("--api-key", default="")
    a = ap.parse_args()
    with open(a.file, "rb") as f:
        df = load_file(f.read(), a.file)
    res = run_pipeline(df, dict(provider=a.provider, model=a.model, api_key=a.api_key),
                       progress=lambda p, m: print(f"[{p:>4.0%}] {m}"))
    open(a.out, "w", encoding="utf-8").write(render_report(res))
    res["etl"].to_csv(a.clean_csv, index=False)
    print(f"Report: {a.out}   Cleaned data: {a.clean_csv}")
    if res["llm_error"]:
        print("LLM note:", res["llm_error"])
