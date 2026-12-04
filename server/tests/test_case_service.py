"""Phase 3 case service: ownership, routing, handoff packets, findings, human ownership."""

import uuid

import pytest

from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.database import session as dbs
from app.schemas import CaseRecordOut
from app.services import case_service as cs
from app.services import refund_service


def new_case(order_id=4471, types=("duplicate_charge", "late_delivery", "cold_food")):
    with dbs.SessionLocal() as db, db.begin():
        case = cs.create_case(db, customer_id=1, order_id=order_id)
        cs.add_issues(db, case, [{"type": t, "customer_text": t} for t in types])
        return case.case_id


def test_order_must_belong_to_the_customer():
    with dbs.SessionLocal() as db, db.begin():
        case = cs.create_case(db, customer_id=1)
        with pytest.raises(NotFoundError):
            cs.set_case_order(db, case, 4490)  # Foxy's
        with pytest.raises(NotFoundError):
            cs.set_case_order(db, case, 9999)  # missing: same answer
        with pytest.raises(ConflictError):
            cs.assign_issues(db, case, [], "billing_specialist")  # no verified order yet
        cs.set_case_order(db, case, 4471)
        with pytest.raises(ConflictError):
            cs.set_case_order(db, case, 4478)  # a case is about one order


def test_issues_get_ids_and_an_open_type_is_not_added_twice():
    case_id = new_case()
    with dbs.SessionLocal() as db, db.begin():
        case = cs.get_case(db, case_id)
        assert [i["issue_id"] for i in case.issues] == ["I1", "I2", "I3"]
        assert cs.add_issues(db, case, [{"type": "duplicate_charge", "customer_text": "again"}]) == []
        with pytest.raises(Exception):
            cs.add_issues(db, case, [{"type": "teleport"}])


@pytest.mark.parametrize("issue_id, specialist", [("I1", "delivery_specialist"), ("I3", "billing_specialist")])
def test_an_issue_only_goes_to_the_specialist_that_owns_it(issue_id, specialist):
    case_id = new_case()
    with dbs.SessionLocal() as db, db.begin():
        with pytest.raises(BadRequestError):
            cs.assign_issues(db, cs.get_case(db, case_id), [issue_id], specialist)


def test_handoff_packet_carries_everything_the_brief_lists():
    case_id = new_case()
    with dbs.SessionLocal() as db, db.begin():
        packet = cs.assign_issues(db, cs.get_case(db, case_id), ["I2", "I3"], "delivery_specialist")
    data = packet.model_dump()
    assert set(data) == {"case_id", "customer_id", "order_id", "issues", "evidence_refs", "findings",
                         "action_status", "next_owner"}
    assert (data["case_id"], data["customer_id"], data["order_id"], data["next_owner"]) == (case_id, 1, 4471, "delivery_specialist")


def test_only_the_assigned_specialist_records_a_finding():
    case_id = new_case()
    with dbs.SessionLocal() as db, db.begin():
        case = cs.get_case(db, case_id)
        cs.assign_issues(db, case, ["I2"], "delivery_specialist")
        with pytest.raises(ConflictError):
            cs.record_finding(db, case, "I2", agent="billing_specialist", finding={}, evidence_refs=[])
        with pytest.raises(BadRequestError):
            cs.record_quality_report(db, case, "I3", "  ")


def test_a_combined_refund_is_linked_to_the_case_with_its_references():
    case_id = new_case()
    with dbs.SessionLocal() as db:
        result = refund_service.process_refund_request(db, customer_id=1, order_id=4471, rules=["R1", "R2"],
                                                       cold_reported=True, request_key=uuid.uuid4().hex, case_id=case_id)
    with dbs.SessionLocal() as db, db.begin():
        case = cs.get_case(db, case_id)
        cs.record_refund_result(db, case, ["I1", "I2", "I3"], result)
        record = CaseRecordOut.model_validate(cs.case_record(db, case))
    assert sorted(r.amount_inr for r in record.refunds) == [68, 340]
    assert record.case.status == "resolved" and all("TXN-" in i.outcome for i in record.case.issues)


def test_a_person_can_take_an_unresolved_issue():
    with dbs.SessionLocal() as db, db.begin():
        case = cs.create_case(db, customer_id=1, order_id=4478)
        cs.add_issues(db, case, [{"type": "other", "customer_text": "₹5000 goodwill"}])
        with pytest.raises(BadRequestError):
            cs.assign_issues(db, case, ["I1"], "billing_specialist")
        cs.hand_to_human(db, case, "I1", reason="goodwill")
        assert case.status == "waiting_human" and len(cs.unsettled_issues(case)) == 1
        cs.take_ownership(db, case, "I1", owner="reviewer-1")
        assert cs.unsettled_issues(case) == []


def test_another_customer_cannot_open_the_case():
    case_id = new_case()
    with dbs.SessionLocal() as db:
        assert cs.get_customer_case(db, 2, case_id) is None
        assert cs.get_customer_case(db, 1, case_id) is not None


def test_a_failed_step_leaves_nothing_half_written():
    case_id = new_case()
    with dbs.SessionLocal() as db:
        events_before = len(cs.list_events(db, case_id))
    with pytest.raises(RuntimeError):
        with dbs.SessionLocal() as db, db.begin():
            case = cs.get_case(db, case_id)
            cs.record_event(db, case_id, agent="front_desk", event_type="note")
            cs.hand_to_human(db, case, "I1", reason="x")
            raise RuntimeError("crash mid-step")
    with dbs.SessionLocal() as db:
        assert len(cs.list_events(db, case_id)) == events_before
        assert cs.get_case(db, case_id).issues[0]["status"] == "open"
