"""OpenRouter streaming client pinned to the requested free ERNIE model."""
import json
import os

import requests
import streamlit as st

URL = "https://openrouter.ai/api/v1/chat/completions"
MODEL = "baidu/ernie-5.5-flash-preview:free"


def _api_key():
    try:
        key = st.secrets.get("OPENROUTER_API_KEY")
    except Exception:
        key = None
    key = key or os.environ.get("OPENROUTER_API_KEY")
    # strip stray spaces / quotes / "Bearer " that are easy to paste into secrets by mistake
    if key:
        key = str(key).strip().strip("\"'").removeprefix("Bearer ").strip()
    return key or None


def _error_detail(response):
    """Pull OpenRouter's own error message out of a failed response."""
    try:
        err = response.json().get("error", {})
        msg = err.get("message") if isinstance(err, dict) else str(err)
        return (msg or "")[:300]
    except Exception:
        try:
            return response.text[:300]
        except Exception:
            return ""


def stream_chat(messages, model=None):
    """Stream assistant text; model is fixed server-side, never visitor-selected."""
    key = _api_key()
    if not key:
        yield "⚠️ OPENROUTER_API_KEY is not configured in the app secrets."
        return

    produced = False
    try:
        with requests.post(
            URL,
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
                "HTTP-Referer": "https://streamlit.io",
                "X-Title": "Heston-Lewis Engine",
            },
            stream=True,
            timeout=60,
            # 700 tokens can be eaten entirely by a reasoning model's "thinking", leaving no answer
            json={"model": MODEL, "messages": messages[-9:], "stream": True, "max_tokens": 2000},
        ) as response:
            if response.status_code == 401:
                yield "⚠️ OpenRouter rejected the key (401). Check OPENROUTER_API_KEY in the Streamlit secrets."
                return
            if response.status_code == 402:
                yield f"⚠️ OpenRouter says credit/privacy settings block this call (402). {_error_detail(response)}"
                return
            if response.status_code == 404:
                yield ("⚠️ OpenRouter found no endpoint for this model (404). For :free models, enable "
                       "'Enable free endpoints that may publish prompts' at openrouter.ai/settings/privacy. "
                       f"{_error_detail(response)}")
                return
            if response.status_code == 429:
                yield "⚠️ The free model is rate limited (429); wait a minute and retry."
                return
            if response.status_code >= 400:
                yield f"⚠️ OpenRouter error {response.status_code}: {_error_detail(response)}"
                return
            for line in response.iter_lines():
                if not line or not line.startswith(b"data: ") or line == b"data: [DONE]":
                    continue
                try:
                    payload = json.loads(line[6:])
                except ValueError:
                    continue
                if payload.get("error"):  # errors can arrive mid-stream with HTTP 200
                    err = payload["error"]
                    yield f"⚠️ OpenRouter error: {err.get('message', err) if isinstance(err, dict) else err}"
                    return
                try:
                    delta = payload["choices"][0].get("delta", {}).get("content")
                except (KeyError, IndexError, TypeError, AttributeError):
                    continue
                if delta:
                    produced = True
                    yield delta
        if not produced:
            yield "⚠️ The model returned an empty answer. Please retry."
    except requests.RequestException as exc:
        yield f"⚠️ Could not reach OpenRouter ({type(exc).__name__}). Check the app connection and retry."
