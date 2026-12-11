from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select

from .config import get_settings
from .db import init_db, session_factory
from .models import User
from .routers import auth, chat, documents
from .security import hash_password

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("autoinsight")


def _seed_demo_user() -> None:
    s = get_settings()
    if not (s.demo_email and s.demo_password):
        return
    with session_factory()() as db:
        if not db.scalar(select(User).where(User.email == s.demo_email.lower())):
            db.add(User(email=s.demo_email.lower(), name="Demo reviewer", password_hash=hash_password(s.demo_password)))
            db.commit()
            log.info("Seeded demo account %s", s.demo_email)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    _seed_demo_user()
    if not documents.SERVERLESS:
        documents.requeue_unfinished()
    yield


app = FastAPI(title="Hyundai AutoInsight", version="1.0.0", lifespan=lifespan)

origins = [o.strip() for o in get_settings().cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware, allow_origins=origins, allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["Content-Type"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("Referrer-Policy", "same-origin")
    if request.url.path.endswith("/file"):
        resp.headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'; sandbox"
    else:
        resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    return resp


app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(chat.router)


@app.get("/api/health")
def health():
    return {"ok": True}


@app.exception_handler(Exception)
async def unhandled(_: Request, exc: Exception):
    log.exception("Unhandled error", exc_info=exc)
    return JSONResponse({"detail": "Something went wrong on our side. Try again."}, status_code=500)


# Serve the built React app (production / Docker). In dev, Vite serves it and proxies /api.
_dist = Path(get_settings().frontend_dist)
if _dist.is_dir():
    app.mount("/assets", StaticFiles(directory=_dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            return JSONResponse({"detail": "Not found."}, status_code=404)
        f = (_dist / path).resolve()
        if path and f.is_file() and _dist.resolve() in f.parents:
            return FileResponse(f)
        return FileResponse(_dist / "index.html")
