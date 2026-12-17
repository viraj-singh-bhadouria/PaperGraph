"""Centralized configuration for the PaperGraph backend."""

import os
from pathlib import Path

from dotenv import load_dotenv

# Load environment variables from backend/.env if present
_BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(_BACKEND_DIR / ".env")


_BYTES_PER_MB = 1024 * 1024
_DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
_DEFAULT_MAX_CHARS = 30000
_DEFAULT_MAX_UPLOAD_MB = 15
_DEFAULT_HTTP_TIMEOUT_SECONDS = 20
_DEFAULT_CACHE_DB_PATH = "data/papergraph.db"
_DEFAULT_ALLOWED_ORIGINS = ["http://localhost:3000", "http://127.0.0.1:3000"]


def _get_positive_int_env(name: str, default: int) -> int:
    """Parse a positive integer environment variable (> 0) or return default."""
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw.strip())
    except ValueError as exc:
        raise ValueError(
            f"Environment variable {name} must be an integer, got {raw!r}"
        ) from exc
    if value <= 0:
        raise ValueError(
            f"Environment variable {name} must be greater than 0, got {value}"
        )
    return value


def _get_origins_env(name: str, default: list[str]) -> list[str]:
    """Parse a comma-separated CORS origins list or return default if unset."""
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL: str = (
    os.getenv("GEMINI_MODEL", _DEFAULT_GEMINI_MODEL).strip() or _DEFAULT_GEMINI_MODEL
)

MAX_CHARS: int = _get_positive_int_env("MAX_CHARS", _DEFAULT_MAX_CHARS)
MAX_UPLOAD_MB: int = _get_positive_int_env("MAX_UPLOAD_MB", _DEFAULT_MAX_UPLOAD_MB)
MAX_UPLOAD_BYTES: int = MAX_UPLOAD_MB * _BYTES_PER_MB
HTTP_TIMEOUT_SECONDS: int = _get_positive_int_env(
    "HTTP_TIMEOUT_SECONDS", _DEFAULT_HTTP_TIMEOUT_SECONDS
)

CACHE_DB_PATH: str = (
    os.getenv("CACHE_DB_PATH", _DEFAULT_CACHE_DB_PATH).strip() or _DEFAULT_CACHE_DB_PATH
)
ALLOWED_ORIGINS: list[str] = _get_origins_env(
    "ALLOWED_ORIGINS",
    _DEFAULT_ALLOWED_ORIGINS,
)
