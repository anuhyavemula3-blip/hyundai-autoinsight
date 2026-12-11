from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Document, User
from ..rag.index import get_index
from . import extractive, llm
from .types import AgentResult

log = logging.getLogger("autoinsight.agent")


def llm_enabled() -> bool:
    return bool(get_settings().anthropic_api_key)


def run(db: Session, user: User, question: str, history: list[dict]) -> AgentResult:
    idx = get_index(db, user.id)
    docs = db.scalars(select(Document).where(Document.user_id == user.id, Document.status == "ready")).all()
    library = [
        {"model": d.model or "Unlabelled", "title": d.title, "pages": d.pages, "variants": (d.meta or {}).get("variants", [])}
        for d in docs
    ]
    variants = sorted({v for d in docs for v in (d.meta or {}).get("variants", [])}, key=len, reverse=True)

    if llm_enabled() and idx.entries:
        try:
            return llm.answer(idx, question, history, library)
        except Exception as e:  # network, auth, quota, model name... never leave the user without an answer
            log.warning("LLM agent failed (%s); falling back to extractive mode", e)
            res = extractive.answer(idx, question, history, variants)
            res.trace.insert(0, {"step": "fallback", "reason": f"{type(e).__name__}: language model unavailable, answered from brochure text directly"})
            return res
    return extractive.answer(idx, question, history, variants)
