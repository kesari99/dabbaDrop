"""Refund intent is decided in the backend from the customer's own words (review C04, C12)."""

import pytest

from app.utils import asks_for_refund, is_plain_refund_talk, wants_remedy

QUESTIONS_AND_REFUSALS = [
    "Was I charged twice for order #4471?",
    "Was I charged twice for order #4471? I don't want a refund.",
    "Was I charged twice for order #4471? I do not want a refund, just checking",
    "No refund needed, just tell me if I was charged twice for #4471",
    "Did you charge me twice? Don't refund anything yet.",
    "is my order 4478 refunded",
    "did you refund me for 4471?",
    "no refund for order 4478",
    "You charged me twice for 4471. I don't want a refund, just letting you know.",
    "You didn't charge me twice, all good.",
    "The food was not cold, it was fine.",
    "Was my biryani late?",
    # Follow-up review: curly apostrophes (as phones type them) and refund-status questions
    "Was I charged twice for order #4471? I don\u2019t want a refund.",
    "You charged me twice for order #4471, but I don\u2019t want a refund.",
    "You charged me twice for 4471, I didn\u2019t ask for a refund.",
    "I don\u2019t need my money back, just checking order 4471.",
    "You charged me twice for order #4471. Has the extra \u20b9340 already been refunded?",
    "I was charged twice on order #4471. Was that refunded already?",
    "Has the extra charge on order #4471 already been refunded?",
    "The food wasn\u2019t cold, it was fine.",
]

REQUESTS_AND_COMPLAINTS = [
    "Please refund the duplicate charge on order #4471.",
    "I was charged twice for order #4471. Please refund the extra charge.",
    "Refund me for order 4471",
    "Can you refund the extra charge?",
    "I want my money back for order 4478",
    "Give me a ₹5000 goodwill credit for order #4490.",
    "yes refund for the order 4478",
    "ok, refund that",
    "go ahead and refund order 4478",
    "My biryani arrived 50 minutes late, it was cold, and you charged me twice.",
    "You charged me twice for order 4471.",
    "I was double charged on 4478",
    "The food was cold",
    "You charged me twice for 4471 \u2013 I\u2019d like a refund.",
    "Can you refund the extra charge on 4471?",
]


@pytest.mark.parametrize("text", QUESTIONS_AND_REFUSALS)
def test_questions_and_refusals_do_not_ask_for_money(text):
    assert wants_remedy(text) is False


@pytest.mark.parametrize("text", REQUESTS_AND_COMPLAINTS)
def test_requests_and_complaints_ask_for_a_remedy(text):
    assert wants_remedy(text) is True


def test_a_question_about_a_refund_is_not_a_request():
    assert asks_for_refund("Has the refund for 4478 been processed?") is False


@pytest.mark.parametrize(
    "text, expected",
    [("and I want a refund", True), ("I don't want a refund", True),
     ("Give me a ₹5000 goodwill credit", False), ("compensation for my trouble", False)],
)
def test_plain_refund_talk_is_not_a_problem_of_its_own(text, expected):
    assert is_plain_refund_talk(text) is expected
