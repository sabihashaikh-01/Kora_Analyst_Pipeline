"""Thin wrappers for FREE LLM backends. Only compact summaries are ever sent, never raw data."""
import os
import time
import requests

AUTO = "Auto (Gemini, falls back to Groq)"
RULE_BASED = "Rule-based (no LLM, zero setup)"
OLLAMA = "Ollama (local, fully offline)"
GROQ = "Groq (free tier API)"
GEMINI = "Google Gemini (free tier API)"
PROVIDERS = [AUTO, RULE_BASED, OLLAMA, GROQ, GEMINI]

# Keys read from server-side secrets by the app (never typed-in user keys, never sent to the browser).
SERVER_KEYS = {}


def label(provider):
    return {GEMINI: "Gemini", GROQ: "Groq", OLLAMA: "Ollama", AUTO: "Auto", RULE_BASED: "Rule-based"}.get(provider, provider)

# Model names change over time - editable in the UI. Gemini falls back automatically (see below).
DEFAULT_MODELS = {OLLAMA: "llama3.2", GROQ: "openai/gpt-oss-120b", GEMINI: "gemini-3.5-flash"}
ENV_KEYS = {GROQ: "GROQ_API_KEY", GEMINI: "GEMINI_API_KEY"}


GEMINI_FALLBACKS = ["gemini-3.5-flash", "gemini-3.5-flash-lite", "gemini-3.6-flash", "gemini-2.5-flash"]
_GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"


def list_gemini_models(api_key):
    """Models this key can call with generateContent (newest-looking flash models first)."""
    r = requests.get(f"{_GEMINI_BASE}/models", headers={"x-goog-api-key": api_key},
                     params={"pageSize": 200}, timeout=30)
    r.raise_for_status()
    names = [m["name"].split("/")[-1] for m in r.json().get("models", [])
             if "generateContent" in m.get("supportedGenerationMethods", [])]
    flash = [n for n in names if n.startswith("gemini") and "flash" in n
             and not any(x in n for x in ("image", "tts", "live", "audio", "embedding", "robotics"))]
    return sorted(flash, key=lambda n: ("lite" in n, n), reverse=False)


def _gemini_once(prompt, system, model, api_key, timeout):
    r = requests.post(f"{_GEMINI_BASE}/models/{model}:generateContent", timeout=timeout,
                      headers={"x-goog-api-key": api_key},
                      json={"system_instruction": {"parts": [{"text": system}]},
                            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                            "generationConfig": {"temperature": 0.2}})
    return r


RETRYABLE = (500, 502, 503, 504)


def _gemini(prompt, system, model, api_key, timeout, quick=False):
    """Retry a busy model a few times, then fall back to other Flash models."""
    tried, overloaded, discovered = [], False, False
    candidates = [model] + [m for m in GEMINI_FALLBACKS if m != model]
    if quick:                                         # Auto mode: give up fast, Groq is waiting
        candidates = candidates[:2]
    tries = 2 if quick else 3
    while candidates:
        m = candidates.pop(0)
        tried.append(m)
        for attempt in range(tries):                  # 503 = "high demand": wait and retry
            r = _gemini_once(prompt, system, m, api_key, timeout)
            if r.status_code in RETRYABLE and attempt < tries - 1:
                time.sleep(1.5 * (attempt + 1))
                continue
            break
        if r.status_code in RETRYABLE:                # still busy -> try the next model
            overloaded = True
            continue
        if r.status_code == 404 or (r.status_code == 400 and (
                "not found" in r.text.lower() or "not supported" in r.text.lower())):
            if not candidates and not discovered:     # last resort: ask the API what exists
                discovered = True
                try:
                    candidates = [x for x in list_gemini_models(api_key) if x not in tried][:4]
                except Exception:
                    pass
            continue
        if r.status_code == 429:
            raise RuntimeError("Gemini free-tier rate limit hit. Wait a minute and re-run, or lower usage.")
        if r.status_code in (401, 403):
            raise RuntimeError("Gemini rejected the API key. Check it at aistudio.google.com/apikey.")
        r.raise_for_status()
        data = r.json()
        cands = data.get("candidates") or []
        if not cands:
            raise RuntimeError(f"Gemini returned no answer (blocked or empty): {str(data)[:200]}")
        parts = cands[0].get("content", {}).get("parts", [])
        text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
        if not text:
            raise RuntimeError("Gemini returned an empty response.")
        return text
    if overloaded:
        raise RuntimeError("Gemini is overloaded right now (tried " + ", ".join(tried) +
                           "). This is temporary on Google's side - click 'Re-run' in a minute.")
    raise RuntimeError("No working Gemini model found (tried: " + ", ".join(tried) +
                       "). Type a valid model name in the sidebar.")


GROQ_FALLBACKS = ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "llama-3.3-70b-versatile", "llama-3.1-8b-instant"]
_GROQ_BASE = "https://api.groq.com/openai/v1"
_GROQ_SKIP = ("whisper", "orpheus", "guard", "safeguard", "tts", "embed")


def list_groq_models(api_key):
    """Chat models this Groq key can actually use (best-looking first)."""
    r = requests.get(f"{_GROQ_BASE}/models", headers={"Authorization": f"Bearer {api_key}"}, timeout=30)
    r.raise_for_status()
    ids = [m["id"] for m in r.json().get("data", []) if not any(s in m["id"] for s in _GROQ_SKIP)]
    pref = ["gpt-oss-120b", "gpt-oss-20b", "llama-3.3", "llama-3.1", "llama-4", "qwen"]
    return sorted(ids, key=lambda i: next((k for k, p in enumerate(pref) if p in i), 99))


def _groq(prompt, system, model, api_key, timeout):
    """Try the chosen model, then fallbacks, then whatever the API says this key can use."""
    headers = {"Authorization": f"Bearer {api_key}"}
    tried, discovered = [], False
    candidates = [model] + [m for m in GROQ_FALLBACKS if m != model]
    while candidates:
        m = candidates.pop(0)
        tried.append(m)
        for attempt in range(2):
            r = requests.post(f"{_GROQ_BASE}/chat/completions", timeout=timeout, headers=headers, json={
                "model": m, "temperature": 0.2,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]})
            if r.status_code in RETRYABLE and attempt == 0:
                time.sleep(1.5)
                continue
            break
        if r.status_code in RETRYABLE:
            continue
        low = r.text.lower()
        if r.status_code in (400, 403, 404) and any(k in low for k in (
                "model_not_found", "does not exist", "do not have access", "decommissioned", "not supported")):
            if not candidates and not discovered:
                discovered = True
                try:
                    candidates = [x for x in list_groq_models(api_key) if x not in tried][:4]
                except Exception:
                    pass
            continue
        if r.status_code == 429:
            raise RuntimeError("Groq free-tier rate limit hit. Wait a minute and re-run.")
        if r.status_code == 401:
            raise RuntimeError("Groq rejected the API key. Check it at console.groq.com/keys.")
        r.raise_for_status()
        text = (r.json()["choices"][0]["message"].get("content") or "").strip()
        if not text:
            raise RuntimeError("Groq returned an empty response.")
        return text
    raise RuntimeError("No working Groq model found (tried: " + ", ".join(tried) +
                       "). Check console.groq.com/settings/limits or type a model name in the sidebar.")


def call_llm(provider, prompt, system="You are a careful senior data analyst.", model="",
             api_key="", ollama_url="http://localhost:11434", timeout=120, quick=False) -> str:
    if provider == AUTO:
        return _auto(prompt, system, timeout)[0]
    model = model or DEFAULT_MODELS.get(provider, "")
    api_key = api_key or os.getenv(ENV_KEYS.get(provider, ""), "")
    try:
        if provider == OLLAMA:
            r = requests.post(f"{ollama_url.rstrip('/')}/api/chat", timeout=timeout, json={
                "model": model, "stream": False,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]})
            r.raise_for_status()
            return r.json()["message"]["content"].strip()

        if provider == GROQ:
            if not api_key:
                raise RuntimeError("Groq API key missing (free at console.groq.com).")
            return _groq(prompt, system, model, api_key, timeout)

        if provider == GEMINI:
            if not api_key:
                raise RuntimeError("Gemini API key missing (free at aistudio.google.com).")
            return _gemini(prompt, system, model, api_key, timeout, quick)
    except requests.Timeout:
        raise RuntimeError("The model took too long to answer. Try again in a moment.")
    except requests.ConnectionError:
        if provider == OLLAMA:
            raise RuntimeError("Could not connect. Is Ollama running (`ollama serve`) and the model pulled?")
        raise RuntimeError(f"Could not reach {label(provider)}. Check the network connection and try again.")
    except requests.HTTPError as e:
        raise RuntimeError(f"{provider} returned an error: {e.response.status_code} {e.response.text[:200]}")
    raise RuntimeError("No LLM provider selected.")


def _auto(prompt, system, timeout):
    """Try Gemini first, then Groq. Returns (text, provider_that_answered)."""
    order = [p for p in (GEMINI, GROQ) if SERVER_KEYS.get(p) or os.getenv(ENV_KEYS[p], "")]
    if not order:
        raise RuntimeError("Auto mode needs GEMINI_API_KEY and/or GROQ_API_KEY saved in Streamlit Secrets.")
    errors = []
    for p in order:
        try:
            key = SERVER_KEYS.get(p, "")
            text = call_llm(p, prompt, system=system, api_key=key, timeout=timeout, quick=(p != order[-1]))
            return text, p
        except Exception as e:
            errors.append(f"{label(p)}: {e}")
    raise RuntimeError("All engines failed. " + " | ".join(errors))


def call_llm_with_info(provider, prompt, system="You are a careful senior data analyst.", model="",
                       api_key="", ollama_url="http://localhost:11434", timeout=120):
    """Like call_llm but also returns a label of the engine that actually answered."""
    if provider == AUTO:
        text, used = _auto(prompt, system, timeout)
        return text, f"Auto → {label(used)}"
    return call_llm(provider, prompt, system, model, api_key, ollama_url, timeout), label(provider)
