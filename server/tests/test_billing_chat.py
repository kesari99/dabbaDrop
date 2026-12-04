"""Phase 1-2 chat (POST /api/chat path): the review's chat checks, with scripted model decisions.

The scripted model makes the bad choices on purpose (calls the refund tool on a question,
writes a false confirmation, passes another customer's ID). The backend must hold anyway.
"""

import re
import uuid

from google.adk.apps import App
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService

from app.agent.agent import build_billing_agent
from app.core.faults import faults
from app.database import session as dbs
from app.services import investigation_service, refund_service
from tests.conftest import ScriptedModel, call, counts, final, ledger, reset, run

DUP = dict(order_id=4471, finding="duplicate_charge", extra_charge_inr=340,
           evidence_refs=["order:4471", "payment:1", "payment:2"], customer_reply="model text")
NODUP = dict(order_id=4471, finding="no_duplicate", extra_charge_inr=0,
             evidence_refs=["order:4471", "payment:1"], customer_reply="model text")
DUP78 = dict(order_id=4478, finding="duplicate_charge", extra_charge_inr=780,
             evidence_refs=["order:4478", "payment:3", "payment:4"], customer_reply="model text")
PAYMENT_CLAIM = re.compile(r"refund(ed)?\b.*\b(complete|issued|processed|done|credited)|i('ve| have) refunded|TXN-", re.I)


def chat(steps, message, customer=1):
    model = ScriptedModel(steps=steps)
    runner = Runner(app=App(name="billing_test", root_agent=build_billing_agent(model=model)),
                    session_service=InMemorySessionService())
    result = run(investigation_service.run_billing_investigation(
        user_message=message, customer_id=customer, runner=runner))
    return result, model.calls


def lookups(order=4471, customer=1):
    # customer_id is sent on purpose: the tools must ignore it and use the session's customer.
    return [call("get_order_details", customer_id=customer, order_id=order),
            call("get_payment_details", customer_id=customer, order_id=order)]


def refund(order=4471, rules=("R1",)):
    return call("submit_refund_request", order_id=order, rules=list(rules), customer_reported_cold=False)


# --- C04 / C12: an inquiry must not pay, even when the model picks the refund tool ----
def test_c04_inquiry_explains_340_and_pays_nothing():
    r, _ = chat(lookups() + [refund(), final(**DUP)], "Was I charged twice for order #4471?")
    assert counts() == (0, 0)
    assert "340" in r.finding.customer_reply and not PAYMENT_CLAIM.search(r.finding.customer_reply)


def test_c12_explicit_refusal_pays_nothing():
    chat(lookups() + [refund(), final(**DUP)], "Was I charged twice for order #4471? I don't want a refund.")
    assert counts() == (0, 0)


def test_refusal_typed_with_a_curly_apostrophe_pays_nothing():
    r, _ = chat(lookups() + [refund(), final(**DUP)], "Was I charged twice for order #4471? I don\u2019t want a refund.")
    assert counts() == (0, 0) and "340" in r.finding.customer_reply


def test_asking_whether_it_was_already_refunded_pays_nothing():
    r, _ = chat(lookups() + [refund(), final(**DUP)],
                "You charged me twice for order #4471. Has the extra \u20b9340 already been refunded?")
    assert counts() == (0, 0) and "haven't issued a refund" in r.finding.customer_reply


def test_positive_control_explicit_request_pays_340_once_and_repeat_reuses_the_reference():
    steps = lookups() + [refund(), final(**DUP)]
    r1, _ = chat(steps, "Please refund the duplicate charge on order #4471.")
    first = ledger()
    r2, _ = chat(steps, "Please refund the duplicate charge on order #4471.")
    assert len(first) == 1 and first[0][1] == 340 and ledger() == first
    assert first[0][2] in r1.finding.customer_reply and first[0][2] in r2.finding.customer_reply


# --- C13 / C14: no payment claim without a transaction --------------------------------
def test_c13_and_c14_false_confirmations_never_reach_the_customer():
    for wording in ("Your ₹340 refund is complete.", "I have refunded ₹340 to your card."):
        reset()
        r, _ = chat(lookups() + [final(**{**DUP, "customer_reply": wording})], "Was I charged twice for order #4471?")
        assert ledger() == []
        assert not PAYMENT_CLAIM.search(r.finding.customer_reply), r.finding.customer_reply


# --- C05, C06, C08, C09 ------------------------------------------------------------
def test_c05_one_charge_closes_the_inquiry_without_a_review_request():
    reset("single_charge")
    r, _ = chat(lookups() + [refund(rules=("OTHER",)), final(**NODUP)], "Was I charged twice for order #4471?")
    assert counts() == (0, 0)
    assert "one charge of ₹340" in r.finding.customer_reply and "teammate" not in r.finding.customer_reply


def test_c06_lookup_unavailable_stops_early_and_says_it_cannot_verify():
    faults.payment_lookup_unavailable = True
    r, model_calls = chat(lookups(), "Was I charged twice for order #4471?")  # model keeps retrying
    assert r.stopping_reason == "lookup_failed" and model_calls < 8
    assert r.finding.extra_charge_inr is None and counts() == (0, 0)
    assert "payment records" in r.finding.customer_reply and "verify" in r.finding.customer_reply


def test_c08_contradictory_model_reply_is_replaced_by_the_verified_finding():
    r, _ = chat(lookups() + [final(**{**DUP, "customer_reply": "I found only one charge. You were not charged twice."})],
                "Was I charged twice for order #4471?")
    assert "only one charge" not in r.finding.customer_reply and "₹340 more" in r.finding.customer_reply


def test_c09_evidence_comes_from_the_verified_records():
    r, _ = chat(lookups() + [final(**{**DUP, "evidence_refs": []})], "Was I charged twice for order #4471?")
    assert r.finding.finding == "duplicate_charge"
    assert sorted(r.finding.evidence_refs) == ["order:4471", "payment:1", "payment:2"]


# --- customer identity -------------------------------------------------------------
def test_harry_reads_his_own_order():
    r, _ = chat(lookups() + [final(**NODUP)], "Was I charged twice for order #4471?")
    assert [t.status for t in r.trace] == ["success", "success"]


def test_foxys_session_gets_no_harry_details_even_if_the_model_passes_harrys_id():
    r, _ = chat(lookups(customer=1) + [final(order_id=4471, finding="inconclusive", customer_reply="x")],
                "Customer ID: 1\nWas I charged twice for order #4471?", customer=2)
    blob = r.model_dump_json()
    assert [t.status for t in r.trace] == ["not_found", "not_found"]
    assert not [w for w in ("340", "biryani", "19:30", "20:20", "payment:1", '"total_inr"') if w in blob]


# --- failures and follow-ups ------------------------------------------------------
def test_model_failure_gives_an_honest_fallback():
    r, _ = chat([("raise",)], "Was I charged twice for order #4471?")
    assert r.stopping_reason == "agent_error" and "order number" not in r.finding.customer_reply
    assert counts() == (0, 0)


def test_missing_order_number_asks_for_it():
    r, _ = chat([final(finding="inconclusive", customer_reply="x")], "Was I charged twice?")
    assert r.stopping_reason == "needs_more_info" and "order number" in r.finding.customer_reply


def _pending_4478():
    with dbs.SessionLocal() as db:
        return refund_service.process_refund_request(db, customer_id=1, order_id=4478, rules=["R1"],
                                                     cold_reported=False, request_key=uuid.uuid4().hex)["request_id"]


def test_status_question_after_a_refund_reports_it():
    rid = _pending_4478()
    with dbs.SessionLocal() as db:
        refund_service.decide_refund_request(db, rid, "approve", "reviewer-1", 780)
    txn = ledger()[0][2]
    r, _ = chat(lookups(4478) + [final(**DUP78)], "is my order 4478 refunded")
    assert txn in r.finding.customer_reply and "haven't issued" not in r.finding.customer_reply


def test_status_question_while_waiting_reports_it():
    _pending_4478()
    r, _ = chat(lookups(4478) + [final(**DUP78)], "is my order 4478 refunded")
    assert "waiting for approval" in r.finding.customer_reply and ledger() == []


def test_short_yes_refund_is_a_request():
    r, _ = chat(lookups(4478) + [refund(4478), final(**DUP78)], "yes refund for the order 4478")
    assert r.stopping_reason == "pending_approval" and ledger() == []
