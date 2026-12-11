import pytest
"""Exercises the Claude tool-use loop with a scripted fake client (no network, no API key)."""
from types import SimpleNamespace as NS

from app.agent import llm
from app.config import get_settings
from app.models import User
from app.rag.index import get_index
from app.db import session_factory


class FakeClient:
    def __init__(self, script):
        self.script, self.calls = list(script), []
        self.messages = self

    def create(self, **kw):
        self.calls.append(kw)
        return self.script.pop(0)


def _tool(name, **inp):
    return NS(stop_reason="tool_use", content=[NS(type="tool_use", id=f"t{len(name)}", name=name, input=inp)])


def _text(t):
    return NS(stop_reason="end_turn", content=[NS(type="text", text=t)])


def test_tool_loop_cites_only_real_passages(authed, library, monkeypatch):
    with session_factory()() as db:
        uid = db.query(User).filter_by(email="tester@example.com").one().id
        idx = get_index(db, uid)
    fake = FakeClient([
        _tool("search_brochures", query="Alcazar airbags", models=["Alcazar"]),
        _text("The Alcazar has 6 airbags [S1]. It also has a made-up feature [S99].\nSUPPORT: full"),
    ])
    monkeypatch.setattr(llm.anthropic, "Anthropic", lambda **kw: fake)
    monkeypatch.setattr(get_settings(), "anthropic_api_key", "sk-test")
    res = llm.answer(idx, "How many airbags does the Alcazar have?", [], [])
    assert res.mode == "llm" and res.support == "full"
    assert "[S99]" not in res.content and "SUPPORT" not in res.content   # hallucinated citation stripped
    assert [s["id"] for s in res.sources] == ["S1"] and res.sources[0]["model"] == "Alcazar"
    # the model only saw brochure passages as tool output
    result_msg = fake.calls[1]["messages"][-1]["content"][0]["content"]
    assert "6 airbags" in result_msg
    assert any(t["step"] == "retrieve" for t in res.trace)


def test_llm_failure_falls_back_to_extractive(authed, library, monkeypatch):
    from app.agent import core

    def boom(*a, **k):
        raise RuntimeError("api down")

    monkeypatch.setattr(get_settings(), "anthropic_api_key", "sk-test")
    monkeypatch.setattr(core.llm, "answer", boom)
    with session_factory()() as db:
        user = db.query(User).filter_by(email="tester@example.com").one()
        res = core.run(db, user, "List the features of the Aura", [])
    assert res.mode == "extractive" and res.trace[0]["step"] == "fallback" and res.sources


# ---------------- Gemini ----------------

def _gem_text(t):
    return {"candidates": [{"content": {"role": "model", "parts": [{"text": t}]}}]}


def _gem_call(**args):
    return {"candidates": [{"content": {"role": "model", "parts": [{"functionCall": {"name": "search_brochures", "args": args}}]}}]}


class FakeResp:
    def __init__(self, status, body):
        self.status_code, self._b = status, body

    def json(self):
        return self._b


def _gem_client(script, seen):
    class C:
        def __init__(self, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def post(self, url, json=None, headers=None):
            seen.append((url, json, headers))
            return script.pop(0)
    return C


def test_gemini_tool_loop_cites_only_real_passages(authed, library, monkeypatch):
    from app.agent import gemini

    with session_factory()() as db:
        uid = db.query(User).filter_by(email="tester@example.com").one().id
        idx = get_index(db, uid)
    seen = []
    script = [FakeResp(200, _gem_call(query="Alcazar airbags", models=["Alcazar"])),
              FakeResp(200, _gem_text("The Alcazar has 6 airbags [S1] and a made-up thing [S77].\nSUPPORT: full"))]
    monkeypatch.setattr(gemini.httpx, "Client", _gem_client(script, seen))
    monkeypatch.setattr(get_settings(), "gemini_api_key", "test-key")
    res = gemini.answer(idx, "How many airbags does the Alcazar have?", [], [])
    assert res.mode == "llm" and res.support == "full" and "[S77]" not in res.content
    assert res.trace[0] == {"step": "model", "provider": "gemini", "model": get_settings().gemini_model}
    assert [s["id"] for s in res.sources] == ["S1"]
    url, _, headers = seen[0]
    assert "test-key" not in url and headers["x-goog-api-key"] == "test-key"   # key only in a header


def test_gemini_without_retrieval_is_refused(authed, library, monkeypatch):
    from app.agent import gemini

    with session_factory()() as db:
        idx = get_index(db, db.query(User).filter_by(email="tester@example.com").one().id)
    monkeypatch.setattr(gemini.httpx, "Client", _gem_client([FakeResp(200, _gem_text("It does 0-100 in 8.1s.\nSUPPORT: full"))], []))
    monkeypatch.setattr(get_settings(), "gemini_api_key", "test-key")
    res = gemini.answer(idx, "0-100 time?", [], [])
    assert res.support == "none" and not res.sources and "8.1" not in res.content


def test_gemini_rate_limit_falls_back_gracefully(authed, library, monkeypatch):
    from app.agent import core, gemini

    limited = FakeResp(429, {"error": {"message": "quota", "details": [{"retryDelay": "60s"}]}})
    monkeypatch.setattr(gemini.httpx, "Client", _gem_client([limited, limited, limited], []))
    monkeypatch.setattr(get_settings(), "gemini_api_key", "test-key")
    monkeypatch.setattr(get_settings(), "anthropic_api_key", None)
    with session_factory()() as db:
        user = db.query(User).filter_by(email="tester@example.com").one()
        res = core.run(db, user, "List the features of the Aura", [])
    assert res.mode == "extractive" and res.sources
    assert res.trace[0]["step"] == "fallback" and "rate limit" in res.trace[0]["reason"] and "test-key" not in str(res.trace)


def test_placeholder_key_is_not_a_key():
    from app.config import Settings

    assert Settings(gemini_api_key="your-gemini-api-key-here").gemini_api_key is None


def test_gemini_switches_to_fallback_model_on_quota(authed, library, monkeypatch):
    from app.agent import gemini

    with session_factory()() as db:
        idx = get_index(db, db.query(User).filter_by(email="tester@example.com").one().id)
    seen = []
    quota = FakeResp(429, {"error": {"message": "quota", "details": [{"retryDelay": "60s"}]}})
    script = [quota, FakeResp(200, _gem_call(query="Alcazar airbags", models=["Alcazar"])), FakeResp(200, _gem_text("6 airbags [S1].\nSUPPORT: full"))]
    monkeypatch.setattr(gemini.httpx, "Client", _gem_client(script, seen))
    monkeypatch.setattr(get_settings(), "gemini_api_key", "test-key")
    res = gemini.answer(idx, "Airbags in the Alcazar?", [], [])
    assert res.mode == "llm" and res.sources
    assert res.trace[0]["step"] == "fallback" and res.trace[1]["provider"] == "gemini"
    assert "gemini-3.6-flash" in seen[1][0] and get_settings().gemini_model in seen[0][0]


@pytest.fixture(autouse=True)
def _reset_gemini_cooldown():
    from app.agent import gemini

    gemini._cooldown.clear()
    yield
    gemini._cooldown.clear()
