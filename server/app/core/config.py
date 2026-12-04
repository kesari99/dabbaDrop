"""Application settings, read once from server/.env.

Loading the .env file also puts the GOOGLE_* variables into os.environ, which is where
the Google ADK / google-genai client reads its connection settings from.
"""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from app.utils import normalize_db_url

SERVER_DIR = Path(__file__).resolve().parents[2]
PROJECT_DIR = SERVER_DIR.parent

load_dotenv(SERVER_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    app_name: str
    database_url: str
    google_cloud_project: str
    # Gemini model used by the Billing Agent. Change it in .env without touching code.
    gemini_model: str
    # Hard ceiling on LLM calls for one investigation (the "bounded loop").
    agent_max_llm_calls: int
    # Ceiling for one Phase 3 case message (front desk plus both specialists).
    case_max_llm_calls: int
    log_level: str
    # The one reviewer allowed to decide refunds. Decisions are disabled without a token.
    reviewer_id: str
    reviewer_token: str
    # Built React app, served by FastAPI in production.
    client_dist: Path


def _load_settings() -> Settings:
    database_url = normalize_db_url(os.getenv("DATABASE_URL", ""))
    if not database_url:
        raise RuntimeError("DATABASE_URL is not set in server/.env")

    return Settings(
        app_name="DabbaDrop API",
        database_url=database_url,
        google_cloud_project=os.getenv("GOOGLE_CLOUD_PROJECT", ""),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite"),
        agent_max_llm_calls=int(os.getenv("AGENT_MAX_LLM_CALLS", "8")),
        case_max_llm_calls=int(os.getenv("CASE_MAX_LLM_CALLS", "20")),
        log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
        reviewer_id=os.getenv("REVIEWER_ID", "reviewer-1"),
        reviewer_token=os.getenv("REVIEWER_TOKEN", ""),
        client_dist=PROJECT_DIR / "client" / "dist",
    )


settings = _load_settings()
