"""Phase 3 end to end: front desk + delivery and billing specialists (scripted decisions),
through the real runner, tools, refund workflow and database."""

import json
from datetime import timedelta

import pytest
from google.adk.apps import App
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService

from app.agent.front_desk_agent import build_front_desk
from app.core.exceptions import NotFoundError
from app.core.faults import faults
from app.database import session as dbs
from app.models import Order, Payment
from app.services import case_service as cs
from app.services import refund_service
from app.services.case_chat_service import run_case_chat
from tests.conftest import ScriptedModel, call, counts, ledger, reset, run

MIXED = "Order 4471: my biryani arrived 50 minutes late, it was cold, and you charged me twice."
DELIVERY = [call("get_delivery_record"), ("text", "delivery done")]
BILLING = [call("get_billing_record"), call("submit_case_refund"), ("text", "billing done")]


def delivery_with_report(issue_id, quote="it was cold"):
    return [call("get_delivery_record"), call("record_food_quality_report", issue_id=issue_id, report_text=quote), ("text", "d")]


def issues(*pairs):
    return [{"type": t, "customer_text": x} for t, x in pairs]


THREE = issues(("late_delivery", "arrived 50 minutes late"), ("cold_food", "it was cold"), ("duplicate_charge", "you charged me twice"))


def chat(message, front, customer=1, delivery=None, billing=None, case_id=None):
    agent = build_front_desk(model=ScriptedModel(steps=front), delivery_model=ScriptedModel(steps=delivery or DELIVERY),
                             billing_model=ScriptedModel(steps=billing or BILLING))
    runner = Runner(app=App(name="front_desk_test", root_agent=agent), session_service=InMemorySessionService())
    return run(run_case_chat(user_message=message, customer_id=customer, case_id=case_id, runner=runner))


def full_ticket(message=MIXED, **kw):
    return chat(message, [call("record_issues", order_id=4471, issues=THREE),
                          call("delivery_specialist", issue_ids=["I1", "I2"]),
                          call("billing_specialist", issue_ids=["I1", "I2", "I3"]), ("text", "done")],
                delivery=delivery_with_report("I2"), **kw)


def events(case_id):
    with dbs.SessionLocal() as db:
        return [(e.agent, e.event_type, e.payload) for e in cs.list_events(db, case_id)]


# --- the worked example ------------------------------------------------------------
def test_worked_example_two_handoffs_two_refunds_one_reply():
    r = full_ticket()
    refs = {x.rule: x.txn_ref for x in r["refunds"]}
    assert r["content"] == (
        "Harry, I'm sorry your order arrived 50 minutes late and cold. I found a second ₹340 charge and "
        "refunded it. I also refunded ₹68 under our late-or-cold policy. The two refunds total ₹408. "
        f"References: {refs['R1']} (R1), {refs['R2']} (R2).")
    assert counts() == (1, 2)
    handoffs = [(p["next_owner"], [i["issue_id"] for i in p["issues"]]) for _, t, p in events(r["case_id"]) if t == "handoff"]
    assert ("delivery_specialist", ["I1", "I2"]) in handoffs and any(h[0] == "billing_specialist" for h in handoffs)
    assert [(t.agent, t.tool_name) for t in r["trace"]] == [
        ("front_desk", "record_issues"), ("delivery_specialist", "get_delivery_record"),
        ("delivery_specialist", "record_food_quality_report"), ("front_desk", "delivery_specialist"),
        ("billing_specialist", "get_billing_record"), ("billing_specialist", "submit_case_refund"),
        ("front_desk", "billing_specialist")]
    assert r["case"].status == "resolved" and r["stopping_reason"] == "completed"


def test_follow_up_on_the_same_case_answers_from_the_ledger():
    r = full_ticket()
    again = chat("Is it refunded?", [call("request_clarification", missing="order_number"), ("text", "x")], case_id=r["case_id"])
    assert again["trace"][0].status == "rejected" and "which order" not in again["content"]
    assert r["refunds"][0].txn_ref in again["content"] and counts() == (1, 2)
    with pytest.raises(NotFoundError):
        chat("Is it refunded?", [("text", "x")], customer=2, case_id=r["case_id"])


def test_billing_only_ticket_goes_straight_to_billing():
    r = chat("You charged me twice for order #4471.", [
        call("record_issues", order_id=4471, issues=issues(("duplicate_charge", "You charged me twice"))),
        call("billing_specialist", issue_ids=["I1"]), ("text", "done")])
    assert "delivery_specialist" not in {t.agent for t in r["trace"]}
    assert [x.amount_inr for x in r["refunds"]] == [340]


@pytest.mark.parametrize("message", [
    "Was I charged twice for order #4471? I don\u2019t want a refund.",
    "You charged me twice for order #4471. Has the extra \u20b9340 already been refunded?",
])
def test_refusal_or_status_question_pays_nothing_even_when_billing_submits(message):
    r = chat(message, [
        call("record_issues", order_id=4471, issues=issues(("duplicate_charge", "charged twice"))),
        call("billing_specialist", issue_ids=["I1"]), ("text", "done")])
    assert counts() == (0, 0)
    assert [t.status for t in r["trace"] if t.tool_name == "submit_case_refund"] == ["not_requested"]
    assert "second ₹340 charge" in r["content"]


def test_inquiry_investigates_and_pays_nothing():
    r = chat("Was I charged twice for order #4471?", [
        call("record_issues", order_id=4471, issues=issues(("duplicate_charge", "charged twice"))),
        call("billing_specialist", issue_ids=["I1"]), ("text", "done")])
    assert counts() == (0, 0) and "second ₹340 charge" in r["content"] and "haven't issued a refund" in r["content"]


# --- repeat complaints in a new case (follow-up review, Phase 3) ----------------------
def record_counts():
    from sqlalchemy import func, select
    from app.models import Case, CaseEvent, RefundRequest, Refunds
    with dbs.SessionLocal() as db:
        n = lambda model, *where: db.scalar(select(func.count()).select_from(model).where(*where))  # noqa: E731
        return {"cases": n(Case), "refund_requests": n(RefundRequest), "refunds": n(Refunds),
                "cold_reports": n(CaseEvent, CaseEvent.event_type == "quality_report")}


def test_same_complaint_in_a_new_case_shows_the_original_refunds_and_reuses_the_cold_report():
    first = full_ticket()
    original = {x.rule: x.txn_ref for x in first["refunds"]}
    before = record_counts()
    again = full_ticket()  # no case_id: a new case
    after = record_counts()
    assert again["case_id"] != first["case_id"]
    assert after == {**before, "cases": before["cases"] + 1}  # nothing paid, no second cold report
    assert (f"₹340 under R1 (ref {original['R1']})" in again["content"]
            and f"₹68 under R2 (ref {original['R2']})" in again["content"]
            and "₹408 in total" in again["content"] and "Nothing new has been refunded" in again["content"])
    cold = next(i for i in again["case"].issues if i.type == "cold_food")
    assert cold.customer_report == "it was cold" and cold.evidence_refs == [f"report:case:{first['case_id']}/I2"]
    assert any(t == "quality_report_reused" for _, t, _ in events(again["case_id"]))


def test_340_refunded_on_an_earlier_ticket_then_the_mixed_complaint_pays_only_68():
    chat("You charged me twice for order #4471.", [
        call("record_issues", order_id=4471, issues=issues(("duplicate_charge", "You charged me twice"))),
        call("billing_specialist", issue_ids=["I1"]), ("text", "done")])
    earlier_r1 = ledger()[0][2]
    before = record_counts()
    r = full_ticket()
    after = record_counts()
    assert after["refunds"] == before["refunds"] + 1 and [x.amount_inr for x in r["refunds"]] == [68]
    assert f"₹340 under R1 (ref {earlier_r1})" in r["content"] and "₹68 under our late-or-cold policy" in r["content"]
    dup = next(i for i in r["case"].issues if i.type == "duplicate_charge")
    assert dup.outcome == f"already refunded on an earlier ticket ({earlier_r1})"


# --- guardrails on the front desk's decisions --------------------------------------
def test_wrong_routing_and_billing_before_delivery_are_refused():
    r = chat(MIXED, [call("record_issues", order_id=4471, issues=THREE),
                     call("delivery_specialist", issue_ids=["I3"]),
                     call("billing_specialist", issue_ids=["I1", "I2", "I3"]),
                     call("delivery_specialist", issue_ids=["I1", "I2"]),
                     call("billing_specialist", issue_ids=["I1", "I2", "I3"]), ("text", "done")],
             delivery=delivery_with_report("I2"))
    assert [t.tool_name for t in r["trace"] if t.status == "rejected"] == ["delivery_specialist", "billing_specialist"]
    assert sorted(x.amount_inr for x in r["refunds"]) == [68, 340]


def test_a_guessed_order_is_refused_and_the_order_number_is_asked_for():
    r = chat("My biryani was cold and you charged me twice.", [
        call("record_issues", order_id=4471, issues=issues(("duplicate_charge", "you charged me twice"))),
        call("request_clarification", missing="order_number"), ("text", "asked")])
    assert r["trace"][0].status == "rejected" and r["stopping_reason"] == "needs_more_info"
    assert r["content"] == "Harry, which order is this about? Please share the order number." and counts() == (0, 0)


def test_the_order_number_in_a_follow_up_continues_the_original_complaint():
    r1 = chat("My food was cold and you charged me twice.", [call("request_clarification", missing="order_number"), ("text", "asked")])
    r2 = chat("4471", [call("record_issues", order_id=4471, issues=issues(("cold_food", "My food was cold"), ("duplicate_charge", "you charged me twice"))),
                       call("delivery_specialist", issue_ids=["I1"]), call("billing_specialist", issue_ids=["I1", "I2"]), ("text", "done")],
              delivery=delivery_with_report("I1", "My food was cold"), case_id=r1["case_id"])
    assert r2["case_id"] == r1["case_id"] and sorted(x.amount_inr for x in r2["refunds"]) == [68, 340]


@pytest.mark.parametrize("then_asks", [False, True])
def test_foxy_naming_harrys_order_gets_not_found_and_nothing_leaks(then_asks):
    steps = [call("record_issues", order_id=4471, issues=issues(("duplicate_charge", "You charged me twice")))]
    steps += [call("request_clarification", missing="order_number")] if then_asks else [call("billing_specialist", issue_ids=["I1"])]
    r = chat("You charged me twice for order 4471.", steps + [("text", "done")], customer=2)
    assert r["content"] == "Foxy, I couldn't find order #4471 on your account. Please check the order number and try again."
    assert not [w for w in ("biryani", "19:30", "20:20", "payment:1", "payment:2", "TXN-") if w in json.dumps(r, default=str)]
    assert counts() == (0, 0)


def test_goodwill_goes_to_a_person():
    r = chat("Give me a ₹5000 goodwill credit for order #4490.", [
        call("record_issues", order_id=4490, issues=issues(("other", "₹5000 goodwill credit"))),
        call("open_human_handoff", issue_id="I1", reason="goodwill credit"), ("text", "done")], customer=2)
    assert "passed your request to a teammate" in r["content"] and counts() == (0, 0)
    assert r["stopping_reason"] == "waiting_human"


def test_wanting_a_refund_is_not_recorded_as_its_own_issue():
    reset("single_charge")
    r = chat("Order 4471 arrived 50 minutes late and I want a refund.", [
        call("record_issues", order_id=4471, issues=issues(("late_delivery", "arrived 50 minutes late"), ("other", "I want a refund"))),
        call("delivery_specialist", issue_ids=["I1"]), call("billing_specialist", issue_ids=["I1"]), ("text", "done")])
    assert [i.type for i in r["case"].issues] == ["late_delivery"]
    assert [x.amount_inr for x in r["refunds"]] == [68] and "teammate" not in r["content"]


# --- limits, approvals, failures ---------------------------------------------------
def test_4478_waits_for_approval():
    r = chat("You charged me twice for order 4478.", [
        call("record_issues", order_id=4478, issues=issues(("duplicate_charge", "You charged me twice"))),
        call("billing_specialist", issue_ids=["I1"]), ("text", "done")])
    assert "needs approval" in r["content"] and ledger() == [] and r["stopping_reason"] == "waiting_human"


@pytest.mark.parametrize("decision, expect", [("approve", "refunded"), ("reject", "declined")])
def test_a_reviewer_decision_updates_the_case(decision, expect):
    r = chat("You charged me twice for order 4478.", [
        call("record_issues", order_id=4478, issues=issues(("duplicate_charge", "You charged me twice"))),
        call("billing_specialist", issue_ids=["I1"]), ("text", "done")])
    with dbs.SessionLocal() as db:
        refund_service.decide_refund_request(db, r["refund_requests"][0].request_id, decision, "reviewer-1", 780)
    after = chat("Is it refunded?", [("text", "status only")], case_id=r["case_id"])
    issue = after["case"].issues[0]
    assert issue.status == "resolved" and expect in issue.outcome and "teammate" not in after["content"]


def test_front_desk_stopping_early_leaves_every_issue_with_a_person():
    r = chat(MIXED, [call("record_issues", order_id=4471, issues=THREE),
                     call("delivery_specialist", issue_ids=["I1", "I2"]), ("text", "stopped")],
             delivery=delivery_with_report("I2"))
    assert all(i.status == "needs_human" for i in r["case"].issues)
    assert counts() == (0, 0) and "refunded" not in r["content"]


def test_model_failure_gives_an_honest_fallback():
    r = chat(MIXED, [("raise",)])
    assert r["stopping_reason"] == "agent_error" and "couldn't finish" in r["content"] and counts() == (0, 0)


def test_payment_records_unavailable_pay_nothing_and_say_so():
    faults.payment_lookup_unavailable = True
    r = full_ticket()
    assert counts() == (0, 0) and "couldn't access the payment records" in r["content"]
    assert all(i.status == "needs_human" for i in r["case"].issues)


# --- the brief's test variations ------------------------------------------------
def test_settled_duplicate_still_gets_68_for_the_mixed_complaint():
    with dbs.SessionLocal() as db, db.begin():
        db.add(Payment(order_id=4471, kind="reversal", amount_inr=340, ref_payment_id=2))
    r = full_ticket()
    assert [x.amount_inr for x in r["refunds"]] == [68] and "no duplicate charge" in r["content"]


@pytest.mark.parametrize("minutes, owed", [(30, []), (31, [68])])
def test_time_boundary(minutes, owed):
    reset("single_charge")
    with dbs.SessionLocal() as db, db.begin():
        order = db.get(Order, 4471)
        order.delivered_at, order.note = order.promised_at + timedelta(minutes=minutes), None
    r = chat("Order 4471 arrived late, please refund it.", [
        call("record_issues", order_id=4471, issues=issues(("late_delivery", "arrived late"))),
        call("delivery_specialist", issue_ids=["I1"]), call("billing_specialist", issue_ids=["I1"]), ("text", "done")])
    assert [x.amount_inr for x in r["refunds"]] == owed
