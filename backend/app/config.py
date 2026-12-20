"""Application configuration loaded from environment variables and .env files."""

import os
from pathlib import Path
from typing import Optional
from urllib.parse import quote_plus

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[2]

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


def get_n8n_webhook_url() -> Optional[str]:
    """Return the optional n8n webhook URL used to trigger AI triage on new tickets."""
    url = os.getenv("N8N_WEBHOOK_URL", "").strip()
    return url or None
