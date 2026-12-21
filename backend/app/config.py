"""Application configuration loaded from environment variables and .env files."""

import os
from pathlib import Path
from typing import Optional
from urllib.parse import quote_plus

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"

# Load backend/.env if present, then fall back to repository-root .env
load_dotenv(BACKEND_DIR / ".env", override=False)
load_dotenv(REPO_ROOT / ".env", override=False)


def get_database_url() -> str:
    """Return the PostgreSQL SQLAlchemy connection URL from environment variables."""
    direct_url = os.getenv("DATABASE_URL")
    if direct_url:
        return direct_url

    user = os.getenv("POSTGRES_USER", "support_user")
    password = os.getenv("POSTGRES_PASSWORD")
    host = os.getenv("POSTGRES_HOST", "localhost")
    port = os.getenv("POSTGRES_PORT", "5432")
    db_name = os.getenv("POSTGRES_DB", "support_db")

    if not password:
        raise RuntimeError(
            "DATABASE_URL or POSTGRES_PASSWORD must be set. "
            "Copy .env.example to .env at the repository root."
        )

    encoded_user = quote_plus(user)
    encoded_password = quote_plus(password)
    return f"postgresql+psycopg://{encoded_user}:{encoded_password}@{host}:{port}/{db_name}"


def get_gemini_api_key() -> Optional[str]:
    """Return GEMINI_API_KEY if configured, or None if missing/placeholder."""
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key or key == "your_gemini_api_key_here":
        return None
    return key


def get_gemini_model() -> str:
    """Return the Gemini model name configured in .env or the default model."""
    return os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL
