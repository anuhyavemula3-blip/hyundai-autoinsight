"""Vercel serverless entry: the FastAPI app from backend/app (same code as the Render/Docker deploy)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.main import app  # noqa: E402,F401
