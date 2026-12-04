"""Phase 3 specialists in isolation: what each one's tools accept and refuse."""

from google.adk.agents import LlmAgent
from google.adk.apps import App
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from app.agent.billing_specialist import build_billing_specialist
from app.agent.delivery_agent import build_delivery_specialist
from app.database import session as dbs
from app.services import case_service as cs
from app.utils import wants_remedy
from tests.conftest import ScriptedModel, call, counts, ledger, run

MIXED = "My biryani arrived 50 minutes late, it was cold, and you charged me twice."
TEXT = {"duplicate_charge": "you charged me twice", "late_delivery": "arrived 50 minutes late", "cold_food": "it was cold"}
OWNER = {"duplicate_charge": "billing_specialist", "late_delivery": "delivery_specialist", "cold_food": "delivery_specialist"}


def setup(order_id=4471, types_=("duplicate_charge", "late_delivery", "cold_food")):
    with dbs.SessionLocal() as db, db.begin():
        case = cs.create_case(db, customer_id=1, order_id=order_id)
        added = cs.add_issues(db, case, [{"type": t, "customer_text": TEXT[t]} for t in types_])
        ids = {i["type"]: i["issue_id"] for i in added}
        for spec in ("delivery_specialist", "billing_specialist"):
            mine = [ids[t] for t in types_ if OWNER[t] == spec]
            if mine:
                cs.assign_issues(db, case, mine, spec)
        return case.case_id, ids


def run_specialists(case_id, message, handoffs, customer=1, delivery=None, billing=None):
    """A scripted parent hands issues to the real specialists; returns tool results and the case."""
    d = build_delivery_specialist(model=ScriptedModel(steps=delivery or [call("get_delivery_record"), ("text", "d")]))
    b = build_billing_specialist(model=ScriptedModel(steps=billing or [call("get_billing_record"), call("submit_case_refund"), ("text", "b")]))
    parent = LlmAgent(name="front_desk", instruction="test parent", sub_agents=[d, b],
                      model=ScriptedModel(steps=[call(n, issue_ids=ids) for n, ids in handoffs] + [("text", "done")]))
    runner = Runner(app=App(name="specialist_test", root_agent=parent), session_service=InMemorySessionService())

    async def go():
        s = await runner.session_service.create_session(app_name="specialist_test", user_id="u", state={
            "case_id": case_id, "customer_id": customer, "customer_message": message,
            "refund_requested": wants_remedy(message)})
        results = []
        async for ev in runner.run_async(user_id="u", session_id=s.id,
                                         new_message=types.Content(role="user", parts=[types.Part(text=message)])):
            for p in (ev.content.parts if ev.content and ev.content.parts else []):
                if p.function_response and p.function_response.name not in ("delivery_specialist", "billing_specialist"):
                    results.append((ev.author, p.function_response.name, dict(p.function_response.response or {})))
        return results

    results = run(go())
    with dbs.SessionLocal() as db:
        return results, {i["type"]: i for i in cs.get_case(db, case_id).issues}


def cold(issue_id, quote):
    return call("record_food_quality_report", issue_id=issue_id, report_text=quote)


# --- delivery specialist ------------------------------------------------------------
def test_lateness_is_computed_in_code_and_the_order_note_is_not_returned():
    case_id, ids = setup()
    results, issues = run_specialists(case_id, MIXED, [("delivery_specialist", [ids["late_delivery"], ids["cold_food"]])])
    record = results[0][2]
    assert record["minutes_late"] == 50 and record["late_over_30_min"] is True and "note" not in record
    assert issues["late_delivery"]["recommendation"] == "R2" and issues["late_delivery"]["evidence_refs"] == ["order:4471"]


def test_customers_own_cold_report_is_recorded():
    case_id, ids = setup()
    _, issues = run_specialists(case_id, MIXED, [("delivery_specialist", [ids["late_delivery"], ids["cold_food"]])],
                                delivery=[call("get_delivery_record"), cold(ids["cold_food"], "it was cold"), ("text", "d")])
    assert issues["cold_food"]["customer_report"] == "it was cold" and issues["cold_food"]["recommendation"] == "R2"


def test_cold_reports_the_customer_never_made_are_rejected():
    for message, quote in [("My biryani arrived 50 minutes late.", "the food was cold"),          # invented
                           ("My biryani arrived late.", "Customer reports the biryani arrived cold."),  # the order note
                           ("the delivery guy was rude", "rude")]:                                  # not about cold
        case_id, ids = setup()
        results, issues = run_specialists(case_id, message, [("delivery_specialist", [ids["late_delivery"], ids["cold_food"]])],
                                          delivery=[call("get_delivery_record"), cold(ids["cold_food"], quote), ("text", "d")])
        assert results[1][2]["status"] == "rejected", quote
        assert issues["cold_food"]["customer_report"] is None and issues["cold_food"]["recommendation"] == "none"


def test_on_time_4478_gets_no_r2():
    case_id, ids = setup(order_id=4478, types_=("late_delivery",))
    results, issues = run_specialists(case_id, "4478 was late", [("delivery_specialist", [ids["late_delivery"]])])
    assert results[0][2]["minutes_late"] == -2 and issues["late_delivery"]["recommendation"] == "none"


def test_foxys_session_cannot_read_or_change_harrys_case():
    case_id, ids = setup()
    results, issues = run_specialists(case_id, MIXED, [("delivery_specialist", [ids["late_delivery"], ids["cold_food"]])],
                                      customer=2, delivery=[call("get_delivery_record"), cold(ids["cold_food"], "it was cold"), ("text", "d")])
    assert results[0][2]["status"] == "not_found" and results[1][2]["status"] == "rejected"
    assert issues["late_delivery"]["finding"] is None


# --- billing specialist -------------------------------------------------------------
def test_one_combined_ticket_340_plus_68():
    case_id, ids = setup()
    results, issues = run_specialists(
        case_id, MIXED,
        [("delivery_specialist", [ids["late_delivery"], ids["cold_food"]]), ("billing_specialist", [ids["duplicate_charge"]])],
        delivery=[call("get_delivery_record"), cold(ids["cold_food"], "it was cold"), ("text", "d")])
    submit = next(r for _, n, r in results if n == "submit_case_refund")
    assert submit["status"] == "issued" and submit["amount_inr"] == 408 and counts() == (1, 2)
    assert all(i["status"] == "resolved" for i in issues.values())


def test_resubmitting_a_paid_case_returns_the_original_references():
    case_id, ids = setup()
    handoffs = [("delivery_specialist", [ids["late_delivery"], ids["cold_food"]]), ("billing_specialist", [ids["duplicate_charge"]])]
    run_specialists(case_id, MIXED, handoffs, delivery=[call("get_delivery_record"), cold(ids["cold_food"], "it was cold"), ("text", "d")])
    first = {t for _, _, t in ledger()}
    results, _ = run_specialists(case_id, MIXED, [("billing_specialist", [ids["duplicate_charge"]])])
    submit = next(r for _, n, r in results if n == "submit_case_refund")
    assert submit["status"] == "already_issued" and {x["txn_ref"] for x in submit["refunds"]} == first
    assert counts() == (1, 2)


def test_billing_cannot_submit_while_delivery_work_is_unfinished():
    case_id, ids = setup()
    results, _ = run_specialists(case_id, MIXED, [("billing_specialist", [ids["duplicate_charge"]])])
    assert next(r for _, n, r in results if n == "submit_case_refund")["status"] == "waiting_for_delivery"
    assert counts() == (0, 0)


def test_billing_question_records_the_finding_but_pays_nothing():
    case_id, ids = setup(types_=("duplicate_charge",))
    results, issues = run_specialists(case_id, "Was I charged twice for order #4471?", [("billing_specialist", [ids["duplicate_charge"]])])
    assert next(r for _, n, r in results if n == "submit_case_refund")["status"] == "not_requested"
    assert issues["duplicate_charge"]["recommendation"] == "R1" and counts() == (0, 0)


def test_foxys_session_cannot_refund_harrys_case():
    case_id, ids = setup()
    results, _ = run_specialists(case_id, MIXED, [("billing_specialist", [ids["duplicate_charge"]])], customer=2)
    assert next(r for _, n, r in results if n == "get_billing_record")["status"] == "not_found"
    assert next(r for _, n, r in results if n == "submit_case_refund")["status"] == "blocked"
    assert counts() == (0, 0)
