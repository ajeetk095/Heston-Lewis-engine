"""OpenRouter streaming client with automatic free-model fallback.

Why: a single ``:free`` model is often rate limited (HTTP 429) by OpenRouter or by its upstream provider,
and has a hard per-day cap shared by all ``:free`` ids.  This client therefore

* tries the preferred model first (``MODEL``), then other currently-available free chat models
  (the live list from OpenRouter's public /models endpoint, cached 10 min, static fallback list);
* puts a model that just failed on a short cool-down so the next question does not hit it again;
* only commits to a model once it has produced text, so the visitor never sees a half failure;
* retries once after a short pause if every candidate was merely rate limited;
* never raises into the UI: failures are returned as one clear "⚠️ ..." message.
"""
import json
import os
import threading
import time

import requests
import streamlit as st

URL = "https://openrouter.ai/api/v1/chat/completions"
MODELS_URL = "https://openrouter.ai/api/v1/models"
MODEL = "baidu/ernie-5.5-flash-preview:free"          # preferred; always tried first when not cooling down
STATIC_FALLBACKS = [                                   # last resort if the live model list cannot be fetched
    "meta-llama/llama-3.3-70b-instruct:free", "openai/gpt-oss-20b:free", "google/gemma-3-27b-it:free",
    "mistralai/mistral-small-3.2-24b-instruct:free", "qwen/qwen3-235b-a22b:free", "z-ai/glm-4.5-air:free",
]
PREFER = ("llama-3.3", "gpt-oss", "gemma", "mistral", "qwen", "glm", "deepseek")   # families that follow instructions well
MAX_TRIES = 5
COOL_429, COOL_OTHER = 75, 300                        # seconds a failed model is skipped
LIST_TTL = 600

_lock = threading.Lock()
_cool: dict[str, float] = {}
_list_cache: dict = {"at": 0.0, "ids": []}
LAST_MODEL: str | None = None


def _api_key():
    try:
        key = st.secrets.get("OPENROUTER_API_KEY")
    except Exception:
        key = None
    key = key or os.environ.get("OPENROUTER_API_KEY")
    if key:                                            # tolerate quotes / spaces / "Bearer " pasted into secrets
        key = str(key).strip().strip("\"'").removeprefix("Bearer ").strip()
    return key or None


def _error_detail(response):
    try:
        err = response.json().get("error", {})
        msg = err.get("message") if isinstance(err, dict) else str(err)
        return (msg or "")[:300]
    except Exception:
        try:
            return response.text[:300]
        except Exception:
            return ""


def free_models() -> list[str]:
    """Free text-chat model ids, cached.  Never raises."""
    now = time.time()
    with _lock:
        if _list_cache["ids"] and now - _list_cache["at"] < LIST_TTL:
            return list(_list_cache["ids"])
    ids: list[str] = []
    try:
        r = requests.get(MODELS_URL, timeout=8)
        if r.status_code == 200:
            for m in r.json().get("data", []):
                mid = str(m.get("id", ""))
                pr = m.get("pricing") or {}
                arch = m.get("architecture") or {}
                free = mid.endswith(":free") or (str(pr.get("prompt")) in ("0", "0.0") and str(pr.get("completion")) in ("0", "0.0"))
                text_out = "text" in (arch.get("output_modalities") or ["text"])
                text_in = "text" in (arch.get("input_modalities") or ["text"])
                if mid and free and text_out and text_in and "embed" not in mid and ":free" in mid:
                    ids.append(mid)
    except Exception:
        ids = []
    ids = ids or list(STATIC_FALLBACKS)
    ids.sort(key=lambda i: next((n for n, p in enumerate(PREFER) if p in i), len(PREFER)))
    with _lock:
        _list_cache.update(at=now, ids=ids)
    return list(ids)


def candidates() -> list[str]:
    """Preferred model first, then other free models, skipping those cooling down."""
    now = time.time()
    order = [MODEL] + [m for m in free_models() if m != MODEL]
    with _lock:
        live = [m for m in order if _cool.get(m, 0) <= now]
    return (live or order)[:MAX_TRIES]


def _cooldown(model, seconds):
    with _lock:
        _cool[model] = time.time() + seconds


def _try_model(key, model, messages):
    """Yield text chunks from one model.  Raises _Fail before any text if the model cannot answer."""
    try:
        resp = requests.post(
            URL, stream=True, timeout=(8, 45),
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                     "HTTP-Referer": "https://streamlit.io", "X-Title": "Heston-Lewis Engine"},
            json={"model": model, "messages": messages[-9:], "stream": True, "max_tokens": 1500},
        )
    except requests.RequestException as exc:
        raise _Fail(0, f"network ({type(exc).__name__})")
    with resp:
        if resp.status_code != 200:
            raise _Fail(resp.status_code, _error_detail(resp))
        started = False
        for line in resp.iter_lines():
            if not line or not line.startswith(b"data: ") or line == b"data: [DONE]":
                continue
            try:
                payload = json.loads(line[6:])
            except ValueError:
                continue
            if payload.get("error"):
                err = payload["error"]
                msg = err.get("message", "") if isinstance(err, dict) else str(err)
                code = err.get("code", 0) if isinstance(err, dict) else 0
                if started:
                    raise _MidStream(msg)
                raise _Fail(int(code) if str(code).isdigit() else 502, msg)
            try:
                delta = payload["choices"][0].get("delta", {}).get("content")
            except (KeyError, IndexError, TypeError, AttributeError):
                continue
            if delta:
                started = True
                yield delta
        if not started:
            raise _Fail(204, "empty answer")


class _Fail(Exception):
    def __init__(self, status, detail=""):
        super().__init__(f"{status} {detail}")
        self.status, self.detail = status, detail


class _MidStream(Exception):
    pass


def stream_chat(messages, model=None):
    """Stream assistant text.  ``model`` is ignored on purpose: the server chooses (never the visitor)."""
    global LAST_MODEL
    key = _api_key()
    if not key:
        yield "⚠️ OPENROUTER_API_KEY is not configured in the app secrets."
        return

    seen = []                                           # (status, detail) of every failed attempt
    for round_ in range(2):
        for m in candidates():
            produced = False
            try:
                for chunk in _try_model(key, m, messages):
                    produced = True
                    yield chunk
                LAST_MODEL = m
                return
            except _MidStream:
                if produced:
                    yield "\n\n⚠️ The answer was cut short by the AI provider. Ask again to continue."
                    return
            except _Fail as f:
                seen.append((f.status, f.detail))
                if f.status == 401:
                    yield "⚠️ OpenRouter rejected the API key (401). Check OPENROUTER_API_KEY in the Streamlit secrets."
                    return
                _cooldown(m, COOL_429 if f.status == 429 else COOL_OTHER)
        # every candidate failed; if it was only rate limiting, pause once and try again
        if round_ == 0 and seen and all(s in (429, 0, 502, 503, 204) for s, _ in seen):
            time.sleep(3)
            continue
        break

    details = " ".join(d.lower() for _, d in seen)
    if "per-day" in details or "per day" in details or "daily" in details:
        yield ("⚠️ The free AI quota for today is used up. It resets daily; adding a few dollars of OpenRouter credit "
               "raises the free-model daily limit. Everything else in the app still works.")
    elif any(s in (402, 404) for s, _ in seen) and "data policy" in details:
        yield ("⚠️ OpenRouter blocks free models until you allow them: open openrouter.ai/settings/privacy and enable "
               "'Enable free endpoints that may publish prompts'.")
    else:
        yield ("⚠️ All free AI models are busy right now. Please press the button again in about a minute "
               "(your question was not lost).")
