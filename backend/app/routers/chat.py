from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..agent import core
from ..db import get_db
from ..deps import current_user
from ..models import Conversation, Message, User
from ..rag.embeddings import get_embedder

router = APIRouter(prefix="/api", tags=["chat"])


def msg_out(m: Message) -> dict:
    return {
        "id": m.id, "role": m.role, "content": m.content, "sources": m.sources or [], "trace": m.trace or [],
        "support": m.support, "mode": m.mode, "created_at": m.created_at.isoformat(),
    }


def conv_out(c: Conversation) -> dict:
    return {"id": c.id, "title": c.title, "updated_at": c.updated_at.isoformat()}


def _owned(db: Session, user: User, cid: int) -> Conversation:
    c = db.get(Conversation, cid)
    if not c or c.user_id != user.id:
        raise HTTPException(404, "Conversation not found.")
    return c


@router.get("/chat/status")
def status(user: User = Depends(current_user)):
    from ..config import get_settings

    s = get_settings()
    p = core.provider()
    return {"llm": p != "none", "provider": p, "model": s.gemini_model if p == "gemini" else s.anthropic_model if p == "claude" else None,
            "embedder": get_embedder().name}


@router.get("/conversations")
def list_conversations(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Conversation).where(Conversation.user_id == user.id).order_by(Conversation.updated_at.desc()).limit(100)
    ).all()
    return [conv_out(c) for c in rows]


@router.post("/conversations", status_code=201)
def create_conversation(user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = Conversation(user_id=user.id)
    db.add(c)
    db.commit()
    return conv_out(c)


@router.get("/conversations/{cid}")
def get_conversation(cid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = _owned(db, user, cid)
    return {**conv_out(c), "messages": [msg_out(m) for m in c.messages]}


@router.delete("/conversations/{cid}", status_code=204)
def delete_conversation(cid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(_owned(db, user, cid))
    db.commit()


class Ask(BaseModel):
    content: str = Field(min_length=1, max_length=2000)


@router.post("/conversations/{cid}/messages")
def ask(cid: int, body: Ask, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = _owned(db, user, cid)
    question = body.content.strip()
    if not question:
        raise HTTPException(422, "Type a question first.")
    history = [{"role": m.role, "content": m.content} for m in c.messages]

    user_msg = Message(conversation_id=c.id, role="user", content=question)
    db.add(user_msg)
    if c.title == "New conversation":
        c.title = question[:60] + ("…" if len(question) > 60 else "")
    db.commit()

    result = core.run(db, user, question, history)

    reply = Message(
        conversation_id=c.id, role="assistant", content=result.content, sources=result.sources,
        trace=result.trace, support=result.support, mode=result.mode,
    )
    db.add(reply)
    c.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"conversation": conv_out(c), "user_message": msg_out(user_msg), "assistant_message": msg_out(reply)}
