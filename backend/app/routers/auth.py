from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import COOKIE_NAME, current_user
from ..models import AuthSession, User
from ..security import (
    DUMMY_HASH,
    hash_password,
    hash_token,
    login_limiter,
    new_session_token,
    password_problem,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class Registration(Credentials):
    name: str = Field(default="", max_length=120)


def user_out(u: User) -> dict:
    return {"id": u.id, "email": u.email, "name": u.name or u.email.split("@")[0]}


def _start_session(request: Request, response: Response, db: Session, user: User) -> None:
    s = get_settings()
    token, token_hash = new_session_token()
    expires = datetime.now(timezone.utc) + timedelta(days=s.session_days)
    db.add(AuthSession(token_hash=token_hash, user_id=user.id, expires_at=expires))
    db.commit()
    secure = s.cookie_secure if s.cookie_secure is not None else (
        request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
    )
    response.set_cookie(
        COOKIE_NAME, token, httponly=True, samesite="lax", secure=secure,
        max_age=s.session_days * 86400, path="/",
    )


@router.post("/register", status_code=201)
def register(body: Registration, request: Request, response: Response, db: Session = Depends(get_db)):
    if not get_settings().allow_signup:
        raise HTTPException(403, "Sign-ups are closed on this deployment.")
    problem = password_problem(body.password)
    if problem:
        raise HTTPException(422, problem)
    email = body.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "An account with this email already exists. Try signing in.")
    user = User(email=email, name=body.name.strip(), password_hash=hash_password(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "An account with this email already exists. Try signing in.")
    _start_session(request, response, db, user)
    return user_out(user)


@router.post("/login")
def login(body: Credentials, request: Request, response: Response, db: Session = Depends(get_db)):
    email = body.email.lower()
    ip = request.client.host if request.client else "?"
    key = f"{ip}|{email}"
    if not login_limiter.check(key):
        raise HTTPException(429, "Too many attempts. Wait a few minutes and try again.")
    user = db.scalar(select(User).where(User.email == email))
    ok = verify_password(body.password, user.password_hash if user else DUMMY_HASH)
    if not user or not ok:
        login_limiter.hit(key)
        raise HTTPException(401, "Email or password is incorrect.")
    login_limiter.clear(key)
    _start_session(request, response, db, user)
    return user_out(user)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    token = request.cookies.get(COOKIE_NAME)
    if token:
        sess = db.scalar(select(AuthSession).where(AuthSession.token_hash == hash_token(token)))
        if sess:
            db.delete(sess)
            db.commit()
    response.delete_cookie(COOKIE_NAME, path="/")


@router.get("/me")
def me(user: User = Depends(current_user)):
    return user_out(user)
