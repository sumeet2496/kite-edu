"""Optional language layer (Google Gemini over REST). Kite's own agent engine decides
what to do and fetches every fact from the verified database; the LLM only turns those
facts into a natural reply. If GEMINI_API_KEY is missing or a
call fails, callers fall back to the engine's own deterministic replies.

The key is read from the environment (.env), never from code."""
import json
import os
import ssl
import urllib.error
import urllib.request

API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def _ssl_context():
    """Use certifi's CA bundle when available (fixes bare Python installs with no system certs)."""
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:  # noqa: BLE001
        return None


def fast_model():
    return os.environ.get("GEMINI_MODEL", "gemini-3.5-flash")


def strong_model():
    return os.environ.get("GEMINI_STRONG_MODEL", "gemini-pro-latest")


def available():
    return bool(os.environ.get("GEMINI_API_KEY")) and os.environ.get("KITE_LLM", "on") != "off"


def generate(system, user, model=None, temperature=0.3, max_tokens=2048, history=None, timeout=40, response_json=False):
    """Returns text, or None on any failure (callers must have a fallback)."""
    if not available():
        return None
    contents = []
    for h in history or []:
        contents.append({"role": "model" if h["role"] == "assistant" else "user", "parts": [{"text": h["content"]}]})
    contents.append({"role": "user", "parts": [{"text": user}]})
    generation = {"temperature": temperature, "maxOutputTokens": max_tokens}
    if response_json:
        generation["responseMimeType"] = "application/json"  # ask Gemini for valid JSON only
    body = {"systemInstruction": {"parts": [{"text": system}]}, "contents": contents,
            "generationConfig": generation}
    req = urllib.request.Request(API.format(model=model or fast_model()), data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_API_KEY"]})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_ssl_context()) as r:
            data = json.loads(r.read())
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        _log(f"gemini error: {e}")
        return None
    cands = data.get("candidates") or []
    if not cands or cands[0].get("finishReason") in ("SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST"):
        return None
    parts = (cands[0].get("content") or {}).get("parts") or []
    text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
    return text or None


def _log(msg):
    try:
        from . import db
        db.audit("llm", "error", msg[:400])
    except Exception:  # noqa: BLE001
        pass
