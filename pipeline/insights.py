"""Narrative insights: LLM (optional) with a deterministic rule-based fallback."""
import json
from . import llm
from .fmt import fmt, money


def _r(x, n=3):
    return round(x, n) if isinstance(x, float) else x


def build_summary(analysis: dict, clean_info: dict, types: dict) -> dict:
    """Compact, aggregate-only summary - this is the ONLY thing sent to an LLM."""
    stats = {c: {k: _r(v) for k, v in s.items()} for c, s in list(analysis["numeric_stats"].items())[:15]}
    return {
        "dataset": analysis["overview"],
        "cleaning_actions": clean_info["log"][:15],
        "column_types": types,
        "numeric_stats": stats,
        "top_correlations": analysis["top_correlations"][:8],
        "group_effects": analysis["group_effects"][:6],
        "trends": analysis["trends"][:6],
        "categorical_top_values_pct": dict(list(analysis["categorical_summary"].items())[:6]),
        "outliers": {c: v["count"] for c, v in clean_info["outliers"].items()},
        "currency": "Indian Rupees (INR, symbol ₹)",
        "money_columns": analysis.get("money_cols", []),
    }


def rule_based_insights(analysis: dict, clean_info: dict) -> str:
    ov = analysis["overview"]
    mc = analysis.get("money_cols", [])
    L = ["## Executive summary",
         f"The cleaned dataset has **{ov['rows']:,} rows** and **{ov['columns']} columns**. "
         f"Cleaning applied {len(clean_info['log'])} step(s), including removing "
         f"{clean_info.get('duplicates_removed', 0)} duplicate row(s) and filling "
         f"{sum(clean_info.get('imputed', {}).values())} missing value(s).", "", "## Key findings"]
    for t in analysis["trends"][:3]:
        L.append(f"- **{t['metric']}** is {t['direction']} over time "
                 f"({t['pct_change_first_vs_last_third']:+.0f}% from the first to the last third of the "
                 f"period, {t['granularity']} {t['agg']}); it peaked around {t['peak_period']} "
                 f"at {fmt(t['metric'], t['peak_value'], mc)}.")
    for e in analysis["group_effects"][:3]:
        L.append(f"- **{e['category']}** explains {e['variance_explained_pct']}% of the variation in "
                 f"**{e['metric']}**: '{e['top_group']}' is highest (avg {fmt(e['metric'], e['top_mean'], mc)}) and "
                 f"'{e['bottom_group']}' lowest (avg {fmt(e['metric'], e['bottom_mean'], mc)}).")
    for p in analysis["top_correlations"][:3]:
        d = "positive" if p["r"] > 0 else "negative"
        s = "strong" if abs(p["r"]) >= 0.7 else "moderate"
        L.append(f"- **{p['a']}** and **{p['b']}** show a {s} {d} correlation (r = {p['r']}).")
    for c, v in list(clean_info["outliers"].items())[:2]:
        L.append(f"- **{c}** has {v['count']} outlier(s) ({v['pct']}%) outside "
                 f"[{fmt(c, v['lower'], mc)}, {fmt(c, v['upper'], mc)}] - worth checking.")
    if len(L) == 4:
        L.append("- No strong patterns detected automatically; see the charts for distributions.")
    L += ["", "## Recommended next steps",
          "- Verify flagged outliers with the data owner before removing them.",
          "- Investigate the strongest group differences and correlations above as drivers.",
          "- Correlation is not causation: validate relationships with domain knowledge or experiments."]
    return "\n".join(L)


def generate_insights(analysis, clean_info, types, cfg):
    """Returns (markdown, error_or_None, engine_label)."""
    fallback = rule_based_insights(analysis, clean_info)
    provider = cfg.get("provider", llm.RULE_BASED)
    if provider == llm.RULE_BASED:
        return fallback, None, "Rule-based"
    summary = json.dumps(build_summary(analysis, clean_info, types), default=str)
    prompt = (
        "Below is a JSON summary of a dataset after automatic cleaning and analysis. "
        "Write a concise report in Markdown with exactly these sections: "
        "'## Executive summary' (3-4 sentences), '## Key findings' (5-7 bullets, each citing specific "
        "numbers from the JSON), '## Data quality notes' (2-3 bullets), "
        "'## Recommended next steps' (3 bullets). Use ONLY facts and numbers present in the JSON; "
        "do not invent data. Do not claim causation from correlation. All monetary values are in Indian Rupees: write them with the ₹ symbol (e.g. ₹12,500 or ₹2.4 Cr / ₹4.5 L), never $ or USD.\n\nJSON:\n" + summary)
    try:
        text, used = llm.call_llm_with_info(provider, prompt, model=cfg.get("model", ""),
                                            api_key=cfg.get("api_key", ""),
                                            ollama_url=cfg.get("ollama_url", "http://localhost:11434"))
        return text, None, used
    except Exception as e:
        return fallback, str(e), "Rule-based (LLM failed)"
