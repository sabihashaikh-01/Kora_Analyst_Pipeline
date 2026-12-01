"""Thin wrappers for FREE LLM backends. Only compact summaries are ever sent, never raw data."""
import os
import time
import requests

RULE_BASED = "Rule-based (no LLM, zero setup)"
OLLAMA = "Ollama (local, fully offline)"
GROQ = "Groq (free tier API)"
GEMINI = "Google Gemini (free tier API)"
PROVIDERS = [RULE_BASED, OLLAMA, GROQ, GEMINI]

# Model names change over time - editable in the UI. Gemini falls back automatically (see below).
DEFAULT_MODELS = {OLLAMA: "llama3.2", GROQ: "llama-3.3-70b-versatile", GEMINI: "gemini-3.5-flash"}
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


def _gemini(prompt, system, model, api_key, timeout):
    """Retry a busy model a few times, then fall back to other Flash models."""
    tried, overloaded, discovered = [], False, False
    candidates = [model] + [m for m in GEMINI_FALLBACKS if m != model]
    while candidates:
        m = candidates.pop(0)
        tried.append(m)
        for attempt in range(3):                      # 503 = "high demand": wait and retry
            r = _gemini_once(prompt, system, m, api_key, timeout)
            if r.status_code in RETRYABLE and attempt < 2:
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


def call_llm(provider, prompt, system="You are a careful senior data analyst.", model="",
             api_key="", ollama_url="http://localhost:11434", timeout=120) -> str:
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
            r = requests.post("https://api.groq.com/openai/v1/chat/completions", timeout=timeout,
                              headers={"Authorization": f"Bearer {api_key}"},
                              json={"model": model, "temperature": 0.2, "messages": [
                                  {"role": "system", "content": system}, {"role": "user", "content": prompt}]})
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"].strip()

        if provider == GEMINI:
            if not api_key:
                raise RuntimeError("Gemini API key missing (free at aistudio.google.com).")
            return _gemini(prompt, system, model, api_key, timeout)
    except requests.Timeout:
        raise RuntimeError("The model took too long to answer. Try again in a moment.")
    except requests.ConnectionError:
        raise RuntimeError("Could not connect. Is Ollama running (`ollama serve`) and the model pulled?")
    except requests.HTTPError as e:
        raise RuntimeError(f"{provider} returned an error: {e.response.status_code} {e.response.text[:200]}")
    raise RuntimeError("No LLM provider selected.")
