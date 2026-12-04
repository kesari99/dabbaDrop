"""Phase 2 refund workflow: amounts, limits, replays, ownership and human decisions."""

import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace as NS

import pytest

from app.core.exceptions import ConflictError
from app.core.faults import faults
from app.database import session as dbs
from app.models import Payment
from app.services import refund_service as w
from tests.conftest import counts, ledger, reset

REVIEWER = "reviewer-1"


def go(customer, order, rules, cold=False, key=None):
    with dbs.SessionLocal() as db:
        return w.process_refund_request(db, customer_id=customer, order_id=order, rules=rules,
                                        cold_reported=cold, request_key=key or uuid.uuid4().hex)


def decide(request_id, decision, total=780):
    with dbs.SessionLocal() as db:
        return w.decide_refund_request(db, request_id, decision, REVIEWER, total)


def pending_ids():
    with dbs.SessionLocal() as db:
        return [r.request_id for r in w.list_pending_approvals(db)]


# --- automatic ----------------------------------------------------------------------
def test_duplicate_on_4471_is_refunded_once_and_a_repeat_returns_the_same_reference():
    first = go(1, 4471, ["R1"])
    assert first["status"] == "issued" and first["amount_inr"] == 340
    txn = ledger()[0][2]
    again = go(1, 4471, ["R1"])
    assert again["status"] == "already_issued" and txn in again["customer_reply"]
    assert len(ledger()) == 1


def test_same_ticket_key_replays_and_is_bound_to_its_order():
    key = uuid.uuid4().hex
    go(1, 4471, ["R1"], key=key)
    assert go(1, 4471, ["R1"], key=key)["status"] == "already_issued"
    assert go(1, 4478, ["R1"], key=key)["status"] == "blocked"
    assert len(ledger()) == 1


# --- human decision ------------------------------------------------------------------
def test_4478_waits_for_approval_and_writes_nothing():
    result = go(1, 4478, ["R1"])
    assert result["status"] == "pending_approval" and result["amount_inr"] == 780
    assert ledger() == []
    go(1, 4478, ["R1"])  # asking again reuses the pending request
    assert len(pending_ids()) == 1


def test_approval_issues_the_exact_proposal_once():
    go(1, 4478, ["R1"])
    rid = pending_ids()[0]
    assert decide(rid, "approve")["status"] == "issued"
    assert [(rule, amount) for rule, amount, _ in ledger()] == [("R1", 780)]
    with pytest.raises(ConflictError):
        decide(rid, "approve")
    assert len(ledger()) == 1


def test_rejection_from_the_same_start_writes_nothing_and_cannot_be_approved_later():
    go(1, 4478, ["R1"])
    rid = pending_ids()[0]
    assert decide(rid, "reject")["status"] == "rejected"
    with pytest.raises(ConflictError):
        decide(rid, "approve")
    assert ledger() == []


def test_approving_a_different_total_is_refused():
    go(1, 4478, ["R1"])
    with pytest.raises(ConflictError):
        decide(pending_ids()[0], "approve", total=700)
    assert ledger() == []


def test_a_proposal_that_changed_under_the_reviewer_goes_stale():
    go(1, 4478, ["R1"])
    with dbs.SessionLocal() as db, db.begin():
        db.add(Payment(order_id=4478, kind="reversal", amount_inr=100, ref_payment_id=4))
    assert decide(pending_ids()[0], "approve")["status"] == "stale"
    assert ledger() == []


def test_approval_still_works_after_an_unrelated_refund():
    go(1, 4478, ["R1"])
    rid = pending_ids()[0]
    go(1, 4471, ["R1"])
    assert decide(rid, "approve")["status"] == "issued"


# --- blocked -------------------------------------------------------------------------
def test_another_customers_order_is_blocked_and_reveals_nothing():
    foxy = go(2, 4471, ["R1"])
    missing = go(1, 9999, ["R1"])
    assert foxy["status"] == "blocked" and "340" not in foxy["customer_reply"]
    assert foxy["customer_reply"] == missing["customer_reply"]
    assert counts() == (0, 0)


def test_the_note_on_4490_pays_nothing():
    assert go(2, 4490, ["R1", "R2"])["status"] == "no_eligible_refund"
    assert ledger() == []


@pytest.mark.parametrize("rules", [["OTHER"], ["R1; DROP TABLE refunds"]])
def test_other_remedies_go_to_a_person_and_pay_nothing(rules):
    assert go(2, 4490, rules)["status"] == "needs_human"
    assert ledger() == []


def test_customer_at_the_daily_limit_goes_to_review():
    reset("daily_limit")
    assert len(ledger()) == 3
    assert go(1, 4471, ["R1"])["status"] == "pending_review"
    assert go(1, 4471, ["R1"])["status"] == "pending_review"  # same request, not a second one
    assert len(ledger()) == 3


def test_no_refund_while_payment_records_are_unavailable():
    faults.payment_lookup_unavailable = True
    assert go(1, 4471, ["R1"])["status"] == "unavailable"
    assert ledger() == []


# --- R1 + R2 on the real data ----------------------------------------------------------
def test_duplicate_plus_late_on_4471_is_340_plus_68():
    assert go(1, 4471, ["R1", "R2"])["status"] == "issued"
    assert sorted(a for _, a, _ in ledger()) == [68, 340]


def test_late_and_cold_give_one_r2_remedy():
    go(1, 4471, ["R2"], cold=True)
    assert [(r, a) for r, a, _ in ledger()] == [("R2", 68)]


def test_on_time_4478_owes_r2_only_if_cold_was_reported():
    assert go(1, 4478, ["R2"])["status"] == "no_eligible_refund"
    assert go(1, 4478, ["R2"], cold=True)["amount_inr"] == 156


# --- pure policy ---------------------------------------------------------------------
T = datetime(2026, 1, 1, 20, 0, tzinfo=timezone.utc)


def order(total=340, late_min=0):
    return NS(order_id=1, total_inr=total, promised_at=T, delivered_at=T + timedelta(minutes=late_min))


def pay(pid, kind, amount, ref=None):
    return NS(payment_id=pid, kind=kind, amount_inr=amount, ref_payment_id=ref)


def prior(key, amount, payment_id=None):
    return NS(idem_key=key, amount_inr=amount, payment_id=payment_id)


@pytest.mark.parametrize(
    "the_order, payments, refunds, rules, expected",
    [
        pytest.param(order(late_min=30), [pay(1, "charge", 340)], [], {"R2"}, [], id="exactly-30-min-late-earns-0"),
        pytest.param(order(late_min=31), [pay(1, "charge", 340)], [], {"R2"}, [68], id="31-min-late-earns-68"),
        pytest.param(order(), [pay(1, "charge", 340), pay(2, "charge", 340), pay(3, "reversal", 340, 2)], [], {"R1"}, [],
                     id="duplicate-already-reversed"),
        pytest.param(order(), [pay(1, "charge", 340), pay(2, "charge", 340), pay(3, "reversal", 100, 2)], [], {"R1"}, [240],
                     id="duplicate-partly-reversed"),
        pytest.param(order(), [pay(1, "charge", 340), pay(2, "charge", 340)], [prior("manual", 100, 2)], {"R1"}, [240],
                     id="less-already-refunded-for-that-charge"),
        pytest.param(order(), [pay(1, "charge", 340)], [], {"R1"}, [], id="single-charge-no-duplicate"),
        pytest.param(order(late_min=60), [pay(1, "charge", 340)], [prior("x", 300)], {"R2"}, [40], id="r2-capped-at-refundable"),
        pytest.param(order(late_min=60), [pay(1, "charge", 340)], [prior("x", 340)], {"R2"}, [], id="nothing-left"),
    ],
)
def test_compute_remedy(the_order, payments, refunds, rules, expected):
    new, _ = w.compute_remedy(the_order, payments, refunds, rules, False)
    assert [line.amount_inr for line in new] == expected
