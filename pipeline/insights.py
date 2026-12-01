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
