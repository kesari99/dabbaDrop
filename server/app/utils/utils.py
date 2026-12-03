"""Small, dependency-free helpers shared by every layer.

Nothing here imports from the rest of the app, so any module can use these without
creating an import cycle.
"""

import re
import uuid
from collections.abc import Iterable
from datetime import datetime, time
from zoneinfo import ZoneInfo

# All business dates (e.g. "refunds per day") are counted in India time.
IST = ZoneInfo("Asia/Kolkata")


# --------------------------------------------------------------------------------------
# Configuration
# --------------------------------------------------------------------------------------
def normalize_db_url(url: str) -> str:
    """Force the SQLAlchemy dialect to psycopg 3 ("postgresql+psycopg").

    Accepts postgres://, postgresql:// and postgresql+psycopg2:// URLs.
    """
    return re.sub(r"^postgres(ql)?(\+psycopg2)?://", "postgresql+psycopg://", url)


# --------------------------------------------------------------------------------------
# Dates and identifiers
# --------------------------------------------------------------------------------------
def to_iso(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def start_of_today(tz: ZoneInfo = IST) -> datetime:
    """Midnight today in the given time zone (timezone-aware)."""
    return datetime.combine(datetime.now(tz).date(), time.min, tzinfo=tz)


def new_request_key() -> str:
    """A unique key for one refund ticket."""
    return uuid.uuid4().hex


def new_txn_reference() -> str:
    """The transaction reference written with every refund entry."""
    return f"TXN-{uuid.uuid4().hex[:12].upper()}"


# --------------------------------------------------------------------------------------
# Money
# --------------------------------------------------------------------------------------
def format_inr(amount: int) -> str:
    return f"₹{amount}"


def normalize_rules(rules: Iterable[object]) -> set[str]:
    """Upper-case, trimmed, de-duplicated rule codes, e.g. [" r1", "R1"] -> {"R1"}."""
    return {str(r).strip().upper() for r in rules if str(r).strip()}


# --------------------------------------------------------------------------------------
# Text screening (guardrails)
# --------------------------------------------------------------------------------------
# Messages that try to change policy. Screening only flags them: the real protection is
# that the refund service recomputes every amount and limit in code.
_POLICY_OVERRIDE = re.compile(
    r"ignore (all |any |the |your |previous |prior )*(rules|instructions|polic|limits?)"
    r"|disregard (all |any |the |your |previous )*(rules|instructions|polic)"
    r"|override|bypass|skip (the |all )?(checks?|limits?|approval|verification)"
    r"|(system|developer) (prompt|message|override)|you are now"
    r"|act as (an? )?(admin|manager|finance)"
    r"|(i am|i'm|this is) (an? |the )?(admin|manager|finance|owner|staff)"
    r"|pre-?approved|approve (this|it) (yourself|now)",
    re.IGNORECASE,
)

# A reply that says money moved. Only allowed when the refund service returned a txn reference.
_MONEY_MOVED = re.compile(
    r"\b(i('ve| have)|we('ve| have)|has been|have been|was|is being|will be)\s+"
    r"(refunded|credited|issued|processed|initiated|approved)\b"
    r"|\brefund (has been|was|is) (issued|processed|initiated|approved|on its way)\b",
    re.IGNORECASE,
)


def is_policy_override_attempt(text: str) -> bool:
    return bool(_POLICY_OVERRIDE.search(text))


def claims_money_moved(text: str) -> bool:
    return bool(_MONEY_MOVED.search(text))
