from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    # Storage
    database_url: str = f"sqlite:///{(BASE_DIR / 'data' / 'autoinsight.db').as_posix()}"
    upload_dir: str = "/tmp/uploads" if os.environ.get("VERCEL") else str(BASE_DIR / "data" / "uploads")  # PDFs live in the database; this is a cache
    max_upload_mb: int = 25

    # Auth
    allow_signup: bool = True
    session_days: int = 14
    cookie_secure: bool | None = None  # None = auto (secure when request is https)
    demo_email: str | None = None
    demo_password: str | None = None

    # LLM (optional). Gemini is the primary model; Claude is a second option; with neither the agent runs in grounded "extractive" mode.
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.5-flash-lite"  # fastest reliable free-tier model; override with GEMINI_MODEL
    gemini_fallback_models: str = "gemini-3.6-flash,gemini-3.8-flash"  # tried in order when the main model is rate-limited/overloaded
    gemini_timeout: float = 25.0  # per request; a slower model is skipped, not waited for
    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-sonnet-5-5"
    agent_max_steps: int = 6

    # Embeddings: auto | fastembed | hashing
    embedding_backend: str = "auto"
    fastembed_model: str = "BAAI/bge-small-en-v1.5"

    # Retrieval
    top_k: int = 8
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Frontend build served by the API in production
    frontend_dist: str = str(BASE_DIR.parent / "frontend" / "dist")


    @field_validator("database_url", mode="before")
    @classmethod
    def _clean_database_url(cls, v):
        """Tolerate a connection string pasted with quotes, a `DATABASE_URL=` prefix, or stray line breaks/spaces."""
        if not isinstance(v, str):
            return v
        v = re.sub(r"\s+", "", v)
        v = re.sub(r"^(?:export)?DATABASE_URL=", "", v, flags=re.I).strip("'\"")
        return v or f"sqlite:///{(BASE_DIR / 'data' / 'autoinsight.db').as_posix()}"

    @field_validator("gemini_api_key", "anthropic_api_key", mode="before")
    @classmethod
    def _blank_or_placeholder(cls, v):
        """An empty value or the .env.example placeholder means 'not configured'."""
        v = (v or "").strip()
        return None if not v or v.lower().startswith(("your-", "your_", "sk-ant-xxx", "changeme")) else v


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    Path(s.upload_dir).mkdir(parents=True, exist_ok=True)
    if s.database_url.startswith("sqlite:///"):
        Path(s.database_url.replace("sqlite:///", "", 1)).parent.mkdir(parents=True, exist_ok=True)
    return s
