"""Reviewer identity: only the configured reviewer can decide refunds or take ownership of cases."""

import subprocess
import sys
import uuid

import pytest
from fastapi.testclient import TestClient

from app.database import session as dbs
from app.main import app
from app.models import Payment
from app.services import case_service, refund_service
from tests.conftest import REVIEWER_TOKEN, SERVER_DIR, ledger

client = TestClient(app)


def pending_4478() -> int:
    with dbs.SessionLocal() as db:
        return refund_service.process_refund_request(db, customer_id=1, order_id=4478, rules=["R1"],
                                                     cold_reported=False, request_key=uuid.uuid4().hex)["request_id"]


def decide(request_id, decision="approve", total=780, token=None, **extra):
    headers = {"X-Reviewer-Token": token} if token else {}
    return client.post(f"/api/refund-requests/{request_id}/decision",
                       json={"decision": decision, "expected_total_inr": total, **extra}, headers=headers)


@pytest.mark.parametrize("token, extra", [(None, {}), ("customer-guess", {}), (None, {"reviewer_id": "reviewer-1"})])
def test_customer_cannot_approve(token, extra):
    rid = pending_4478()
    assert decide(rid, token=token, **extra).status_code == 401
    assert ledger() == []


def test_reviewer_approves_the_exact_780_proposal_and_is_recorded():
    rid = pending_4478()
    res = decide(rid, token=REVIEWER_TOKEN)
    assert res.status_code == 200 and res.json()["status"] == "issued"
    assert [(rule, amount) for rule, amount, _ in ledger()] == [("R1", 780)]
    assert ledger()[0][2] in res.json()["customer_reply"]
    assert client.get("/api/refund-requests").json()[0]["decided_by"] == "reviewer-1"


def test_rejection_writes_nothing():
    rid = pending_4478()
    assert decide(rid, "reject", token=REVIEWER_TOKEN).json()["status"] == "rejected"
    assert ledger() == []


def test_a_different_total_is_refused():
    rid = pending_4478()
    assert decide(rid, total=700, token=REVIEWER_TOKEN).status_code == 409
    assert ledger() == []


def test_a_changed_proposal_goes_stale_and_writes_nothing():
    rid = pending_4478()
    with dbs.SessionLocal() as db, db.begin():
        db.add(Payment(order_id=4478, kind="reversal", amount_inr=100, ref_payment_id=4))
    assert decide(rid, token=REVIEWER_TOKEN).json()["status"] == "stale"
    assert ledger() == []


def test_taking_ownership_of_a_case_issue_needs_the_reviewer():
    with dbs.SessionLocal() as db, db.begin():
        case = case_service.create_case(db, customer_id=2, order_id=4490)
        case_service.add_issues(db, case, [{"type": "other", "customer_text": "₹5000 goodwill"}])
        case_service.hand_to_human(db, case, "I1", reason="goodwill")
        case_id = case.case_id
    url = f"/api/cases/{case_id}/issues/I1/ownership"
    assert client.post(url, json={}).status_code == 401
    res = client.post(url, json={}, headers={"X-Reviewer-Token": REVIEWER_TOKEN})
    assert res.status_code == 200 and res.json()["issues"][0]["owner"] == "reviewer-1"


def test_case_record_is_only_visible_to_its_customer():
    with dbs.SessionLocal() as db, db.begin():
        case_id = case_service.create_case(db, customer_id=2, order_id=4490).case_id
    assert client.get(f"/api/cases/{case_id}?customer_id=2").status_code == 200
    assert client.get(f"/api/cases/{case_id}?customer_id=1").status_code == 404


def test_local_reviewer_cli_decides_as_the_configured_reviewer():
    rid = pending_4478()
    refused = subprocess.run([sys.executable, "-m", "app.review_cli", "approve", str(rid), "700"],
                             cwd=SERVER_DIR, capture_output=True, text=True)
    approved = subprocess.run([sys.executable, "-m", "app.review_cli", "approve", str(rid), "780"],
                              cwd=SERVER_DIR, capture_output=True, text=True)
    assert refused.returncode == 1 and "Refused" in refused.stdout
    assert approved.returncode == 0 and "decided by reviewer-1" in approved.stdout
    assert len(ledger()) == 1
