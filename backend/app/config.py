"""Centralized configuration for the PaperGraph backend."""

import os
from pathlib import Path

from dotenv import load_dotenv

# Load environment variables from backend/.env if present
_BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(_BACKEND_DIR / ".env")


def _get_int_env(name: str, default: int) -> int:
    """Parse an integer environment variable or return default if unset/blank."""
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw.strip())
    except ValueError as exc:
        raise ValueError(
            f"Environment variable {name} must be an integer, got {raw!r}"
        ) from exc


def _get_origins_env(name: str, default: list[str]) -> list[str]:
    """Parse a comma-separated CORS origins list or return default if unset."""
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL: str = (
    os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
)

MAX_CHARS: int = _get_int_env("MAX_CHARS", 30000)
MAX_UPLOAD_MB: int = _get_int_env("MAX_UPLOAD_MB", 15)
MAX_UPLOAD_BYTES: int = MAX_UPLOAD_MB * 1024 * 1024
HTTP_TIMEOUT_SECONDS: int = _get_int_env("HTTP_TIMEOUT_SECONDS", 20)

CACHE_DB_PATH: str = (
    os.getenv("CACHE_DB_PATH", "data/papergraph.db").strip() or "data/papergraph.db"
)
ALLOWED_ORIGINS: list[str] = _get_origins_env(
    "ALLOWED_ORIGINS",
    ["http://localhost:3000", "http://127.0.0.1:3000"],
)
