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

# Refund intent. A sentence asks for money only when it names a remedy (refund, money back,
# reimbursement, compensation, credit) together with a request ("please", "can you", "I want",
# "give me", "refund me" ...) and does not negate it ("I don't want a refund").
_INTENT_CLAUSES = re.compile(r"[.!?;\n]+|\bbut\b", re.IGNORECASE)
_REMEDY = re.compile(
    r"\b(refund\w*|money back|reimburs\w*|compensat\w*|credit\w*|pay me back|return my money)\b",
    re.IGNORECASE,
)
# Explicit request words: these make a sentence a request wherever they appear.
_REQUEST = re.compile(
    r"\b(please|pls|kindly|can you|could you|would you|will you|i want|i'd like|i would like|"
    r"i need|need|want|give me|send me|issue|process|initiate|i request|requesting|request|"
    r"i demand|demand|get me|i expect)\b",
    re.IGNORECASE,
)
# Short imperatives ("refund it", "yes, refund for order 4478", "go ahead and refund").
# These only count when the sentence is not a question ("did you refund me?").
_IMPERATIVE = re.compile(
    r"^\s*((yes|yeah|yep|ok|okay|sure|alright|fine|then|so|go ahead( and)?)[\s,!]*)*"
    r"(refund|reimburse|compensate|credit)\b"
    r"|\b(refund|reimburse|compensate|credit|pay) (me|us|it|that|this|them|for)\b",
    re.IGNORECASE,
)
_QUESTION = re.compile(
    r"^\s*(is|are|was|were|did|do|does|has|have|had|when|why|how|what|where|which)\b",
    re.IGNORECASE,
)
# Any "-n't" contraction (don't, didn't, won't, wouldn't, haven't...), its apostrophe-less
# typo ("dont", "didnt"), and plain negations. Text is normalised to straight quotes first.
_NEGATION = re.compile(
    r"\b(\w+n't|dont|didnt|doesnt|wont|do not|did not|does not|will not|no need|not|never|"
    r"without|no)\b",
    re.IGNORECASE,
)


_TYPOGRAPHY = str.maketrans({
    "\u2018": "'", "\u2019": "'", "\u201b": "'", "\u2032": "'", "\u00b4": "'", "`": "'",
    "\u201c": '"', "\u201d": '"', "\u201f": '"', "\u2033": '"',
})


def normalize_text(text: str) -> str:
    """Straight quotes for curly ones: phones and editors type "don’t", not "don't"."""
    return text.translate(_TYPOGRAPHY)


def asks_for_refund(text: str) -> bool:
    """True when the customer's own message asks for a refund or other remedy.

    Only the customer's message counts, never an order note or tool output. Each sentence is
    judged on its own, so "Was I charged twice? I don't want a refund." is False and
    "Was I charged twice? Please refund the extra charge." is True. Questions about a
    refund ("is my order refunded?") are not requests.
    """
    for clause in _INTENT_CLAUSES.split(normalize_text(text)):
        remedy = _REMEDY.search(clause)
        if not remedy:
            continue
        requested = _REQUEST.search(clause) or (
            _IMPERATIVE.search(clause) and not _QUESTION.search(clause)
        )
        if not requested:
            continue
        if _NEGATION.search(clause[: remedy.start()]):
            continue  # "I don't want a refund", "no refund needed"
        return True
    return False


# A complaint states a problem as a fact ("you charged me twice", "it was cold"). Unlike a
# question ("was I charged twice?") it asks for the problem to be put right.
_SENTENCES = re.compile(r"[^.!?\n;]+[.!?]?")
_PROBLEM = re.compile(
    r"\b(charged (me |us )?(twice|double|two times|more than once|again)|double[- ]?charged|"
    r"overcharged|charged (me |us )?(\S+ )?extra|"
    r"(arrived|came|was|delivered|got here|showed up)( \S+){0,3} late|late delivery|"
    r"(arrived|came|was|were|is|delivered)( \S+){0,2} (cold|stone cold|lukewarm|chilled)|"
    r"cold food|food (was )?cold)\b",
    re.IGNORECASE,
)


def reports_problem(text: str) -> bool:
    """True when a sentence states a billing or delivery problem as a complaint, not a question."""
    for sentence in _SENTENCES.findall(normalize_text(text)):
        if sentence.rstrip().endswith("?") or _QUESTION.search(sentence):
            continue
        problem = _PROBLEM.search(sentence)
        # Look for a negation shortly before or inside the phrase: "wasn't late", "was not cold".
        if problem and not _NEGATION.search(sentence[max(0, problem.start() - 25) : problem.end()]):
            return True
    return False


def declines_refund(text: str) -> bool:
    """True when the customer explicitly says they don't want a refund."""
    for clause in _INTENT_CLAUSES.split(normalize_text(text)):
        remedy = _REMEDY.search(clause)
        if remedy and _NEGATION.search(clause[: remedy.start()]):
            return True
    return False


def asks_about_refund_status(text: str) -> bool:
    """True when a sentence asks about a refund instead of requesting one.

    "Has the extra ₹340 already been refunded?", "Did you refund me?", "Is it refunded".
    Such a message is an inquiry, even next to a complaint.
    """
    for sentence in _SENTENCES.findall(normalize_text(text)):
        is_question = sentence.rstrip().endswith("?") or _QUESTION.search(sentence)
        if is_question and _REMEDY.search(sentence) and not _REQUEST.search(sentence):
            return True
    return False


def wants_remedy(text: str) -> bool:
    """The backend's refund-intent decision for one customer message.

    In order:
    1. An explicit refusal ("I don't want a refund") never pays.
    2. An explicit request ("please refund the extra charge") pays.
    3. A question about a refund ("has it already been refunded?") never pays, even next to
       a complaint: the customer is asking what happened, not asking for money.
    4. A complaint stating the problem ("you charged me twice") asks for a remedy.
    Anything else (a plain question) does not.
    """
    if declines_refund(text):
        return False
    if asks_for_refund(text):
        return True
    if asks_about_refund_status(text):
        return False
    return reports_problem(text)


_REFUND_TALK = re.compile(r"\b(refund\w*|money back)\b", re.IGNORECASE)
_SUBSTANTIVE_REMEDY = re.compile(r"goodwill|credit|compensat|voucher|coupon|₹|\d", re.IGNORECASE)


def is_plain_refund_talk(text: str) -> bool:
    """True for text that only wants or refuses a refund ("I want a refund", "no refund").

    That is how the customer feels about remedies for their other problems, not a problem of
    its own. A specific remedy ("₹5000 goodwill credit") is not plain refund talk.
    """
    return bool(_REFUND_TALK.search(text)) and not _SUBSTANTIVE_REMEDY.search(text)


def is_policy_override_attempt(text: str) -> bool:
    return bool(_POLICY_OVERRIDE.search(text))

