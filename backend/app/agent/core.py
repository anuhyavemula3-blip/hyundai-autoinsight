from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Document, User
from ..rag.index import get_index
from . import extractive, gemini, llm
from .types import AgentResult

log = logging.getLogger("autoinsight.agent")


def provider() -> str:
    """Which language model is configured first: gemini (primary) > claude > none (extractive)."""
    s = get_settings()
    return "gemini" if s.gemini_api_key else "claude" if s.anthropic_api_key else "none"


def llm_enabled() -> bool:
    return provider() != "none"


def run(db: Session, user: User, question: str, history: list[dict]) -> AgentResult:
    idx = get_index(db, user.id)
    docs = db.scalars(select(Document).where(Document.user_id == user.id, Document.status == "ready")).all()
    library = [
        {"model": d.model or "Unlabelled", "title": d.title, "pages": d.pages, "variants": (d.meta or {}).get("variants", [])}
        for d in docs
    ]
    variants = sorted({v for d in docs for v in (d.meta or {}).get("variants", [])}, key=len, reverse=True)

    if llm_enabled() and idx.entries:
        s = get_settings()
        attempts = []
        if s.gemini_api_key:
            attempts.append(("gemini", gemini.answer))
        if s.anthropic_api_key:
            attempts.append(("claude", llm.answer))
        failures: list[str] = []
        for name, fn in attempts:
            try:
                res = fn(idx, question, history, library)
                if failures:
                    res.trace.insert(0, {"step": "fallback", "reason": f"{'; '.join(failures)}; answered with {name} instead"})
                return res
            except Exception as e:  # network, auth, quota, model name... never leave the user without an answer
                why = e.reason if isinstance(e, gemini.GeminiError) else "the language model is unavailable"
                log.warning("%s agent failed (%s: %s)", name, type(e).__name__, e)
                failures.append(f"{name}: {why}")
        res = extractive.answer(idx, question, history, variants)
        res.trace.insert(0, {"step": "fallback", "reason": f"{'; '.join(failures)}. Answered directly from brochure text instead"})
        return res
    return extractive.answer(idx, question, history, variants)
