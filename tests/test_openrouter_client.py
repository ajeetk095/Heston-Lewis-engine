import json

from api import openrouter_client as client


class Resp:
    def __init__(self, status=200, lines=(), body=None):
        self.status_code, self._lines, self._body = status, lines, body or {}

    def __enter__(self): return self
    def __exit__(self, *a): return False
    def iter_lines(self): yield from self._lines
    def json(self): return self._body


def ok(text="Hello"):
    return Resp(200, [b'data: ' + json.dumps({"choices": [{"delta": {"content": text}}]}).encode(), b"data: [DONE]"])


def err(status, msg="x"):
    return Resp(status, body={"error": {"message": msg}})


def setup(monkeypatch, behaviour):
    """behaviour: {model: Resp}; unknown models answer 429."""
    calls = []

    def fake_post(url, **kw):
        calls.append(kw["json"]["model"])
        return behaviour.get(kw["json"]["model"], err(429))

    client._cool.clear()
    monkeypatch.setattr(client, "_api_key", lambda: "k")
    monkeypatch.setattr(client, "free_models", lambda: ["a:free", "b:free", "c:free"])
    monkeypatch.setattr(client.requests, "post", fake_post)
    monkeypatch.setattr(client.time, "sleep", lambda s: None)
    return calls


def test_uses_preferred_model_first(monkeypatch):
    calls = setup(monkeypatch, {client.MODEL: ok()})
    assert "".join(client.stream_chat([{"role": "user", "content": "Hi"}], "untrusted/model")) == "Hello"
    assert calls == [client.MODEL]


def test_falls_back_when_rate_limited(monkeypatch):
    calls = setup(monkeypatch, {client.MODEL: err(429), "a:free": err(429), "b:free": ok("From b")})
    assert "".join(client.stream_chat([])) == "From b"
    assert calls == [client.MODEL, "a:free", "b:free"]


def test_failed_model_is_skipped_next_time(monkeypatch):
    calls = setup(monkeypatch, {client.MODEL: err(429), "a:free": ok()})
    list(client.stream_chat([])); calls.clear()
    list(client.stream_chat([]))
    assert client.MODEL not in calls


def test_all_busy_gives_friendly_message(monkeypatch):
    setup(monkeypatch, {})
    out = "".join(client.stream_chat([]))
    assert out.startswith("⚠️") and "busy" in out


def test_daily_quota_message(monkeypatch):
    setup(monkeypatch, {m: err(429, "Rate limit exceeded: free-models-per-day") for m in [client.MODEL, "a:free", "b:free", "c:free"]})
    assert "today" in "".join(client.stream_chat([]))


def test_bad_key_stops_immediately(monkeypatch):
    calls = setup(monkeypatch, {client.MODEL: err(401)})
    assert "401" in "".join(client.stream_chat([])) and calls == [client.MODEL]


def test_empty_answer_falls_through(monkeypatch):
    setup(monkeypatch, {client.MODEL: Resp(200, [b"data: [DONE]"]), "a:free": ok("A")})
    assert "".join(client.stream_chat([])) == "A"


def test_reports_missing_key(monkeypatch):
    monkeypatch.setattr(client, "_api_key", lambda: None)
    assert list(client.stream_chat([])) == ["⚠️ OPENROUTER_API_KEY is not configured in the app secrets."]
