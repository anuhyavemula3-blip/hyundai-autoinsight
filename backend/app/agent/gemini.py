"""Gemini tool-using agent (REST, no extra dependency). Same contract as llm.py: facts only via search_brochures, every claim cited.

The API key is read from server-side settings and sent in a header; it never appears in URLs, logs, errors or API responses.
"""
from __future__ import annotations

import json
import logging
import re
import time

import httpx

from ..config import get_settings
from ..rag.index import UserIndex
from .llm import SYSTEM, _passage, finalize
from .types import AgentResult, SourceBook

log = logging.getLogger("autoinsight.gemini")
ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
RETRY_STATUS = {500, 502, 503, 504}

TOOLS = [{
    "functionDeclarations": [
        {
            "name": "search_brochures",
            "description": (
                "Hybrid (keyword + semantic) search over the user's uploaded Hyundai brochures. Returns numbered passages "
                "with vehicle model, page and section. Call it several times with focused queries."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Focused search, e.g. 'Alcazar safety airbags ADAS' or 'Signature variant sunroof'."},
                    "models": {"type": "array", "items": {"type": "string"}, "description": "Restrict to these vehicle models (exact names from list_library)."},
                    "top_k": {"type": "integer", "description": "Passages to return, 1 to 12 (default 8)."},
                },
                "required": ["query"],
            },
        },
        {
            "name": "list_library",
            "description": "List the uploaded brochures: vehicle model, title, pages and known variant names. Call this first when unsure which models exist.",
            "parameters": {"type": "object", "properties": {}},
        },
    ]
}]

REASONS = {
    "rate_limited": "the Gemini free-tier rate limit was reached",
    "timeout": "Gemini took too long to respond",
    "auth": "the Gemini API key was rejected",
    "blocked": "Gemini declined to answer",
    "unavailable": "Gemini is temporarily unavailable",
    "error": "Gemini returned an error",
}


_cooldown: dict[str, float] = {}  # model -> monotonic time until which it is skipped after a failure
COOLDOWN_S = {"rate_limited": 90, "timeout": 300, "unavailable": 60}  # slow models are not retried on every question


class GeminiError(Exception):
    def __init__(self, kind: str, detail: str = ""):
        super().__init__(detail or kind)
        self.kind = kind

    @property
    def reason(self) -> str:
        return REASONS.get(self.kind, REASONS["error"])


def _retry_delay(body: dict) -> float | None:
    """Gemini reports 'retryDelay': '12s' inside error.details for 429s."""
    for d in (body.get("error") or {}).get("details", []) or []:
        v = d.get("retryDelay")
        if isinstance(v, str) and v.endswith("s"):
            try:
                return float(v[:-1])
            except ValueError:
                return None
    return None


def _generate(client: httpx.Client, model: str, key: str, payload: dict, deadline: float) -> dict:
    url = ENDPOINT.format(model=model)
    attempt = 0
    while True:
        attempt += 1
        try:
            r = client.post(url, json=payload, headers={"x-goog-api-key": key, "Content-Type": "application/json"})
        except httpx.TimeoutException as e:
            raise GeminiError("timeout") from e
        except httpx.HTTPError as e:
            raise GeminiError("unavailable", type(e).__name__) from e
        if r.status_code == 200:
            return r.json()
        try:
            body = r.json()
        except ValueError:
            body = {}
        msg = str((body.get("error") or {}).get("message", ""))[:200]
        if r.status_code == 429:
            raise GeminiError("rate_limited", msg)  # no waiting: the next model answers instead
        if r.status_code in (401, 403):
            raise GeminiError("auth", msg)
        if r.status_code in RETRY_STATUS and attempt < 2 and time.monotonic() + 1 < deadline:
            time.sleep(1)
            continue
        raise GeminiError("unavailable" if r.status_code in RETRY_STATUS else "error", f"HTTP {r.status_code} {msg}")


def _parts(resp: dict) -> tuple[dict, list[dict]]:
    cands = resp.get("candidates") or []
    if not cands:
        raise GeminiError("blocked", str(resp.get("promptFeedback", ""))[:200])
    content = cands[0].get("content") or {}
    if not content.get("parts") and cands[0].get("finishReason") in {"SAFETY", "PROHIBITED_CONTENT", "RECITATION"}:
        raise GeminiError("blocked")
    return content, content.get("parts") or []


def answer(idx: UserIndex, question: str, history: list[dict], library: list[dict]) -> AgentResult:
    """Try the configured model, then the free-tier fallbacks if it is rate-limited or overloaded (quota is per model)."""
    s = get_settings()
    models = [s.gemini_model] + [m.strip() for m in s.gemini_fallback_models.split(",") if m.strip() and m.strip() != s.gemini_model]
    skipped: list[str] = []
    now = time.monotonic()
    live = [m for m in models if _cooldown.get(m, 0) <= now]
    skipped = [f"{m}: skipped, it failed moments ago" for m in models if m not in live]
    models = live or models[:1]  # never skip everything
    for i, model in enumerate(models):
        try:
            res = _answer_with(model, idx, question, history, library)
            if skipped:
                res.trace.insert(0, {"step": "fallback", "reason": f"{'; '.join(skipped)}; answered with {model} instead"})
            return res
        except GeminiError as e:
            if e.kind not in ("rate_limited", "unavailable", "timeout") or i == len(models) - 1:
                if skipped:
                    e.args = (f"{'; '.join(skipped)}; {e}",)
                raise
            skipped.append(f"{model}: {e.reason}")
            if e.kind in COOLDOWN_S:
                _cooldown[model] = time.monotonic() + COOLDOWN_S[e.kind]
            log.warning("gemini model %s failed (%s); trying next", model, e.kind)
    raise GeminiError("error")  # unreachable


def _answer_with(model: str, idx: UserIndex, question: str, history: list[dict], library: list[dict]) -> AgentResult:
    s = get_settings()
    key = s.gemini_api_key or ""
    book, trace = SourceBook(), []
    deadline = time.monotonic() + 60
    contents: list[dict] = [
        {"role": "user" if m["role"] == "user" else "model", "parts": [{"text": m["content"]}]} for m in history[-8:]
    ]
    contents.append({"role": "user", "parts": [{"text": question}]})

    def run_tool(name: str, args: dict) -> str:
        if name == "list_library":
            trace.append({"step": "list_library"})
            return json.dumps(library, indent=1)
        if name == "search_brochures":
            q = str(args.get("query", "")).strip()
            models = args.get("models") or None
            try:
                k = int(args.get("top_k") or s.top_k)
            except (TypeError, ValueError):
                k = s.top_k
            res = idx.search(q, top_k=max(1, min(k, 12)), models=list(models) if models else None)
            trace.append({"step": "retrieve", "query": q, "model": ", ".join(models) if models else None,
                          "found": len(res.hits), "coverage": round(res.coverage, 2)})
            if not res.hits:
                return "No matching passages. The brochures do not appear to cover this."
            return "\n\n---\n\n".join(_passage(book, h) for h in res.hits)
        return f"Unknown tool {name}"

    def call(with_tools: bool) -> dict:
        payload = {
            "systemInstruction": {"parts": [{"text": SYSTEM}]},
            "contents": contents,
            "generationConfig": {"maxOutputTokens": 4096, "temperature": 0.2},
        }
        if with_tools:
            payload["tools"] = TOOLS
        return _generate(client, model, key, payload, deadline)

    # Retrieve once up front (no model round trip) so the first call can usually answer directly; the model
    # may still call search_brochures for anything missing. Comparisons get one search per vehicle named.
    named = [m for m in {str(x.get("model", "")) for x in library if isinstance(x, dict)} if m and m != "Unlabelled" and m.lower() in question.lower()]
    seeded = [run_tool("search_brochures", {"query": question, "models": [m], "top_k": 6}) for m in named[:3]] or [
        run_tool("search_brochures", {"query": question})
    ]
    contents[-1]["parts"][0]["text"] = (
        f"{question}\n\nPassages already retrieved from the brochures for this question (cite them as [S#]; "
        "call search_brochures only if something is missing):\n\n" + "\n\n---\n\n".join(seeded)
    )

    final_text = ""
    with httpx.Client(timeout=s.gemini_timeout) as client:
        for _ in range(s.agent_max_steps):
            content, parts = _parts(call(True))
            calls = [p["functionCall"] for p in parts if "functionCall" in p]
            if not calls:
                final_text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
                break
            contents.append(content)  # echo verbatim, including any thought signatures
            contents.append({"role": "user", "parts": [
                {"functionResponse": {"name": c["name"], "response": {"result": run_tool(c["name"], c.get("args") or {})}}}
                for c in calls
            ]})
        else:
            contents.append({"role": "user", "parts": [{"text": "Write the final answer now from what you have retrieved. End with the SUPPORT line."}]})
            _, parts = _parts(call(False))
            final_text = "".join(p.get("text", "") for p in parts if not p.get("thought"))

    if not final_text.strip():
        raise GeminiError("error", "empty answer")
    claims_support = re.search(r"SUPPORT:\s*(full|partial)", final_text, re.I) is not None
    if not book.items or (claims_support and not re.search(r"\[S\d+", final_text)):  # nothing cited: not grounded
        res = finalize(book, trace, "I can't find this in your uploaded brochures, so I won't guess.\nSUPPORT: none", "gemini", model)
        return res
    return finalize(book, trace, final_text, "gemini", model)
