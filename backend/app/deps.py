from __future__ import annotations

from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_db
from .models import AuthSession, User
from .security import hash_token

COOKIE_NAME = "autoinsight_session"


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    sess = db.scalar(select(AuthSession).where(AuthSession.token_hash == hash_token(token)))
    if not sess:
        raise HTTPException(status_code=401, detail="Your session has ended. Sign in again.")
    expires = sess.expires_at if sess.expires_at.tzinfo else sess.expires_at.replace(tzinfo=timezone.utc)
    if expires < datetime.now(timezone.utc):
        db.delete(sess)
        db.commit()
        raise HTTPException(status_code=401, detail="Your session has expired. Sign in again.")
    user = db.get(User, sess.user_id)
    if not user:
        raise HTTPException(status_code=401, detail="Account not found.")
    return user
