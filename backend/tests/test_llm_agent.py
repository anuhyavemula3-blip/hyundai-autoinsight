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
