"""Claude-powered tool-using agent. It can only learn vehicle facts by calling search_brochures; every claim has to cite a passage."""
from __future__ import annotations

import json
import re

import anthropic

from ..config import get_settings
from ..rag.index import UserIndex
from .types import CITE_RX, AgentResult, SourceBook

SYSTEM = """You are Hyundai AutoInsight, an expert automotive consultant for Hyundai dealership staff and buyers.
Your ONLY source of vehicle facts is the user's uploaded brochures, reachable through the search_brochures tool.

How to work
- Plan first. Decide which vehicles, variants and aspects the question involves. Then search. For comparisons, search each vehicle separately (use the `models` filter) and per aspect: engine/performance, safety, comfort, technology, dimensions. Search again with different wording when a result is thin. Variant questions: search for the variant feature matrix.
- Never use memory for specifications, features, variant availability, prices or ratings. If a fact is not in retrieved passages, it is unknown.
- When the brochures do not support something, say so plainly, e.g. "Not stated in the uploaded brochures." Never fill the gap with a guess, an industry average or a number from memory. Do not invent specifications. Prices and on-road costs are usually absent; say so.
- If two passages disagree, show both and say they differ.
- Quote values exactly as written (units, rpm, variant names). Do not convert or round.

How to answer
- Lead with the answer in one or two sentences, then structure it: use ## / ### headings, bullet lists and Markdown tables. Comparisons MUST be tables: one row per attribute, one column per vehicle or variant; use "Not stated in brochure" for empty cells. Group rows under Engine & performance, Safety, Comfort & convenience, Technology when relevant.
- Cite every factual sentence, bullet and table cell with the passage label in square brackets, like [S3]. Use only labels returned by the tool. Several labels are fine: [S2][S5]. Never cite a label you did not receive.
- Recommendations: state the customer's needs as you understand them, map each need to documented evidence per vehicle, then give a clear pick and the trade-off. If a deciding input is missing (budget, passengers, usage), give a best-effort pick with the assumption stated and ask one short follow-up question. Weigh each need explicitly (for city driving: size and turning/parking aids, transmission choice, visibility cameras and sensors, only as documented) and end with a one-line verdict. Be honest that brochures do not cover price, ride or reliability.
- Write like a knowledgeable consultant: a short conversational lead, then clean structure. Do not paste brochure fragments; rewrite them as clear, specific statements that keep the exact values.
- Table cells must be short (a value, or a brief phrase), never a sentence copied from marketing copy. Name columns by the vehicle or variant, never "Value". When a variant matrix is a seater/layout split, say which layout a row applies to.
- Variant differences: group by what changes (engine/transmission, safety, comfort, technology, exterior) and name the first variant that gets each feature, then list what each step up adds.
- Be concise and professional. No filler, no emojis, no marketing language.
- Finish with exactly one final line: SUPPORT: full | partial | none
  full = every claim is backed by passages; partial = some requested information was not found; none = the brochures do not answer it."""

TOOLS = [
    {
        "name": "search_brochures",
        "description": (
            "Hybrid (keyword + semantic) search over the user's uploaded Hyundai brochures. Returns numbered passages "
            "with vehicle model, page and section. Call it several times with focused queries."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Focused search, e.g. 'Alcazar safety airbags ADAS' or 'Signature variant sunroof'."},
                "models": {"type": "array", "items": {"type": "string"}, "description": "Restrict to these vehicle models (exact names from list_library)."},
                "top_k": {"type": "integer", "minimum": 1, "maximum": 12, "description": "Passages to return (default 8)."},
            },
            "required": ["query"],
        },
    },
    {
        "name": "list_library",
        "description": "List the uploaded brochures: vehicle model, title, pages and known variant names. Call this first when unsure which models exist.",
        "input_schema": {"type": "object", "properties": {}},
    },
]


def _passage(book: SourceBook, h) -> str:
    label = book.cite(h)
    return f"{label} {h.model or 'Unlabelled'} · {h.doc_title} · p.{h.page} · {h.section or 'General'}\n{h.text}"


def answer(idx: UserIndex, question: str, history: list[dict], library: list[dict]) -> AgentResult:
    s = get_settings()
    client = anthropic.Anthropic(api_key=s.anthropic_api_key, max_retries=2, timeout=90)
    book, trace = SourceBook(), []
    msgs: list[dict] = [{"role": m["role"], "content": m["content"]} for m in history[-8:]]
    msgs.append({"role": "user", "content": question})

    def run_tool(name: str, args: dict) -> str:
        if name == "list_library":
            trace.append({"step": "list_library"})
            return json.dumps(library, indent=1)
        if name == "search_brochures":
            q = str(args.get("query", "")).strip()
            models = args.get("models") or None
            k = int(args.get("top_k") or s.top_k)
            res = idx.search(q, top_k=max(1, min(k, 12)), models=models)
            trace.append({"step": "retrieve", "query": q, "model": ", ".join(models) if models else None,
                          "found": len(res.hits), "coverage": round(res.coverage, 2)})
            if not res.hits:
                return "No matching passages. The brochures do not appear to cover this."
            return "\n\n---\n\n".join(_passage(book, h) for h in res.hits)
        return f"Unknown tool {name}"

    final_text = ""
    for step in range(s.agent_max_steps):
        resp = client.messages.create(
            model=s.anthropic_model, max_tokens=3000, system=SYSTEM, tools=TOOLS, messages=msgs,
        )
        text = "".join(b.text for b in resp.content if b.type == "text")
        if resp.stop_reason != "tool_use":
            final_text = text
            break
        msgs.append({"role": "assistant", "content": resp.content})
        results = []
        for b in resp.content:
            if b.type == "tool_use":
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": run_tool(b.name, b.input or {})})
        msgs.append({"role": "user", "content": results})
    else:
        msgs.append({"role": "user", "content": "Write the final answer now from what you have retrieved. End with the SUPPORT line."})
        resp = client.messages.create(model=s.anthropic_model, max_tokens=3000, system=SYSTEM, messages=msgs)
        final_text = "".join(b.text for b in resp.content if b.type == "text")

    return finalize(book, trace, final_text, "claude", s.anthropic_model)


def finalize(book: SourceBook, trace: list[dict], final_text: str, provider: str, model: str) -> AgentResult:
    """Shared by every LLM provider: parse SUPPORT, strip citations that were never retrieved, record which model answered."""
    support = "partial"
    m = re.search(r"^\s*SUPPORT:\s*(full|partial|none)\s*$", final_text, re.I | re.M)
    if m:
        support = m.group(1).lower()
        final_text = (final_text[: m.start()] + final_text[m.end():]).rstrip()
    # models sometimes write [S1, S2] or [S1][S2]; normalise to one label per bracket before validating
    final_text = re.sub(r"\[(S\d+(?:\s*[,;]\s*S\d+)+)\]", lambda m: "".join(f"[{x.strip()}]" for x in re.split(r"[,;]", m.group(1))), final_text)
    final_text = book.strip_unknown(final_text).strip()
    cited = book.cited(final_text)
    if not cited:
        support = "none"  # nothing in the answer is backed by a retrieved passage
    trace.insert(0, {"step": "model", "provider": provider, "model": model})
    return AgentResult(final_text, cited, trace, support, "llm")
