"""Shared test setup.

Tests run against a separate database (dabbadrop_test by default; set TEST_DATABASE_URL to
change it). It is created and migrated automatically, so running the tests never touches the
demo data. The model is replaced by a scripted one, so no Gemini credentials are needed: the
tests check what the backend does with whatever the model decides.

Run from server/:  python -m pytest
"""

import asyncio
import os
from pathlib import Path

from dotenv import dotenv_values

SERVER_DIR = Path(__file__).resolve().parents[1]

# Must happen before anything imports app.*: the engine binds to DATABASE_URL at import time.
_dev_url = dotenv_values(SERVER_DIR / ".env").get("DATABASE_URL") or os.environ.get("DATABASE_URL", "")
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL") or _dev_url.rsplit("/", 1)[0] + "/dabbadrop_test"
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["REVIEWER_TOKEN"] = "test-reviewer-token"
os.environ["REVIEWER_ID"] = "reviewer-1"

import psycopg  # noqa: E402
import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from google.adk.models.base_llm import BaseLlm  # noqa: E402
from google.adk.models.llm_response import LlmResponse  # noqa: E402
from google.genai import types  # noqa: E402
from sqlalchemy import func, select  # noqa: E402

REVIEWER_TOKEN = "test-reviewer-token"


def _create_test_database() -> None:
    from app.utils import normalize_db_url

    url = normalize_db_url(TEST_DATABASE_URL).replace("postgresql+psycopg://", "postgresql://")
    base, name = url.rsplit("/", 1)
    with psycopg.connect(f"{base}/postgres", autocommit=True) as conn:
        if not conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone():
            conn.execute(f'CREATE DATABASE "{name}"')


def pytest_configure(config):
    _create_test_database()
    cfg = Config(str(SERVER_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(SERVER_DIR / "migrations"))
    command.upgrade(cfg, "head")


# --------------------------------------------------------------------------------------
# Data
# --------------------------------------------------------------------------------------
def reset(variant: str = "seeded") -> None:
    """Fresh copy of the assignment's starter records (also clears the outage switch)."""
    from app.database import session as dbs
    from app.database.seed import reset_and_seed

    with dbs.SessionLocal() as db:
        reset_and_seed(db, variant)


@pytest.fixture(autouse=True)
def fresh_data():
    """Every test starts from the seeded data with the outage switch off."""
    from app.core.faults import faults

    reset("seeded")
    faults.clear()
    yield
    faults.clear()


def counts() -> tuple[int, int]:
    """(refund requests, refund entries) in the database."""
    from app.database import session as dbs
    from app.models import RefundRequest, Refunds

    with dbs.SessionLocal() as db:
        return (db.scalar(select(func.count()).select_from(RefundRequest)),
                db.scalar(select(func.count()).select_from(Refunds)))


def ledger() -> list[tuple[str, int, str]]:
    """Refund entries as (rule, amount, txn reference)."""
    from app.database import session as dbs
    from app.models import Refunds

    with dbs.SessionLocal() as db:
        return [(r.rule, r.amount_inr, r.txn_reference)
                for r in db.scalars(select(Refunds).order_by(Refunds.refund_id)).all()]


# --------------------------------------------------------------------------------------
# Scripted model
# --------------------------------------------------------------------------------------
class ScriptedModel(BaseLlm):
    """Stands in for Gemini: returns the scripted decisions in order, repeating the last one.

    Steps: ("call", tool_name, args), ("final", finding_dict) for set_model_response,
    ("text", text) for a final text answer, ("raise",) to simulate a model/API failure.
    """

    model: str = "scripted"
    steps: list = []
    idx: int = 0
    calls: int = 0

    async def generate_content_async(self, llm_request, stream=False):
        self.calls += 1
        kind, *rest = self.steps[min(self.idx, len(self.steps) - 1)]
        self.idx += 1
        if kind == "raise":
            raise RuntimeError("model API unavailable")
        if kind == "text":
            part = types.Part(text=rest[0])
        else:
            name, args = (rest[0], rest[1]) if kind == "call" else ("set_model_response", rest[0])
            part = types.Part(function_call=types.FunctionCall(name=name, args=args))
        yield LlmResponse(content=types.Content(role="model", parts=[part]))


def call(name: str, **args):
    return ("call", name, args)


def final(**finding):
    return ("final", finding)


def run(coro):
    return asyncio.run(coro)
