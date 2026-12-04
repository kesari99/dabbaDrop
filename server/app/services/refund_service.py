"""Refund workflow: the ONLY code path that writes to the `refunds` ledger.

The model may only say *which order* and *which rules* (R1/R2) it wants, plus whether the
customer reported cold food. Every amount, limit and approval decision is made here, from
the current database, in the same order every time:

    0. refuse if the payment ledger cannot be read right now   -> unavailable
    1. verify the customer owns the order                      -> blocked
    2. compute the remedy from the ledger (R1, R2, cap, replays)
    3. check the 500 INR ticket limit          -> pending_approval (nothing written)
    4. check the 3-entries-per-day limit       -> pending_review   (nothing written)
    5. write all lines in one transaction      -> txn references

Only a returned status of "issued" or "already_issued" means money moved.

Transactions: process_refund_request and decide_refund_request open their own transaction
with `db.begin()`, so pass them a session with no transaction in progress.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict, dataclass
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.core.faults import faults
from app.models import RefundRequest, Refunds
from app.services import case_service, customer_service, order_service, payment_service
from app.utils import format_inr, new_txn_reference, normalize_rules, start_of_today

# Policy constants. The model cannot change any of these.
AUTO_LIMIT_INR = 500  # above this, one ticket needs a person's approval
DAILY_ENTRY_LIMIT = 3  # successful refund entries per customer per day
LATE_THRESHOLD = timedelta(minutes=30)  # strictly more than this counts as late
R2_PERCENT = 20
ALLOWED_RULES = {"R1", "R2"}
OPEN_STATUSES = ("pending_approval", "pending_review")


@dataclass(frozen=True)
class Line:
    """One refund line the workflow proposes to pay."""

    rule: str
    amount_inr: int
    idem_key: str
    payment_id: int | None = None
    basis: str | None = None  # R2 only: "late", "cold_reported" or "late+cold_reported"


# --------------------------------------------------------------------------------------
# Pure policy: no DB, no LLM
# --------------------------------------------------------------------------------------
def compute_remedy(
    order: Any,
    payments: Iterable[Any],
    ledger: Iterable[Any],
    rules: set[str],
    cold_reported: bool,
) -> tuple[list[Line], list[Any]]:
    """Return (new_lines, already_issued_refunds) for the requested rules.

    `ledger` = existing refund rows for this order. Replays are detected by idem_key, so a
    repeated request returns the original refund instead of "nothing owed".
    """
    payments = list(payments)
    ledger = list(ledger)
    by_key = {r.idem_key: r for r in ledger}
    new: list[Line] = []
    done: list[Any] = []

    reversed_amt: dict[int, int] = {}
    for p in payments:
        if p.kind == "reversal" and p.ref_payment_id is not None:
            reversed_amt[p.ref_payment_id] = reversed_amt.get(p.ref_payment_id, 0) + p.amount_inr

    refunded_amt: dict[int, int] = {}  # money already refunded against a specific charge
    for r in ledger:
        if r.payment_id is not None:
            refunded_amt[r.payment_id] = refunded_amt.get(r.payment_id, 0) + r.amount_inr

    charges = sorted((p for p in payments if p.kind == "charge"), key=lambda p: p.payment_id)
    net = {c.payment_id: max(c.amount_inr - reversed_amt.get(c.payment_id, 0), 0) for c in charges}

    # R1: the oldest net charges cover the order total; anything beyond that is the extra
    # charge, less whatever was already refunded for that same charge.
    if "R1" in rules:
        to_cover = order.total_inr
        for c in charges:
            covered = min(to_cover, net[c.payment_id])
            to_cover -= covered
            extra = net[c.payment_id] - covered - refunded_amt.get(c.payment_id, 0)
            key = f"{order.order_id}:R1:{c.payment_id}"
            if key in by_key:
                done.append(by_key[key])
            elif extra > 0:
                new.append(Line("R1", extra, key, payment_id=c.payment_id))

    # R2: one remedy for late (strictly > 30 min) and/or cold, capped at what is still refundable.
    if "R2" in rules:
        key = f"{order.order_id}:R2"
        late = (
            order.delivered_at is not None
            and order.promised_at is not None
            and order.delivered_at - order.promised_at > LATE_THRESHOLD
        )
        if key in by_key:
            done.append(by_key[key])
        elif late or cold_reported:
            still_refundable = (
                sum(net.values())
                - sum(r.amount_inr for r in ledger)
                - sum(line.amount_inr for line in new)
            )
            amount = min(order.total_inr * R2_PERCENT // 100, still_refundable)
            if amount > 0:
                basis = "+".join(
                    b for b, on in (("late", late), ("cold_reported", cold_reported)) if on
                )
                new.append(Line("R2", amount, key, basis=basis))

    return new, done


# --------------------------------------------------------------------------------------
# Workflow (called by the agent's refund tool)
# --------------------------------------------------------------------------------------
def process_refund_request(
    db: Session,
    *,
    customer_id: int,
    order_id: int,
    rules: list[str],
    cold_reported: bool,
    request_key: str,
    case_id: int | None = None,
) -> dict[str, Any]:
    """Run the fixed refund workflow for one ticket.

    customer_id and request_key come from the backend (session state), never the model.
    Returns a plain dict because the result is also sent back to the model as a tool result.
    """
    wanted = normalize_rules(rules)

    # 0. If payment records can't be read, nothing can be verified, so no money moves.
    if faults.payment_lookup_unavailable:
        return _outcome(
            "unavailable",
            "I can't verify your payment records right now, so I can't process a refund. "
            "Nothing has been refunded. Please try again shortly.",
        )

    with db.begin():
        # 1. Lock the customer row: serialises the daily count and replays for this customer.
        customer = customer_service.lock_customer(db, customer_id)
        order = order_service.get_customer_order(db, customer_id, order_id)
        if customer is None or order is None:
            # Same answer for "doesn't exist" and "someone else's": nothing leaks.
            return _outcome("blocked", "I couldn't find that order on your account.")

        # Same ticket asked again: return the stored outcome.
        existing = _get_request_by_key(db, request_key)
        if existing is not None:
            if (existing.customer_id, existing.order_id) != (customer_id, order_id):
                return _outcome("blocked", "I couldn't verify that refund request.")
            return _request_state(db, existing)

        # Anything other than R1/R2 (goodwill credit, a specific amount, ...) goes to a person.
        if not wanted or not wanted <= ALLOWED_RULES:
            req = _create_request(
                db,
                request_key=request_key,
                customer_id=customer_id,
                order_id=order_id,
                case_id=case_id,
                lines=[{"rule": r} for r in sorted(wanted)],
                total_inr=0,
                status="pending_review",
            )
            return _outcome(
                "needs_human",
                "I can't refund that automatically, so I've logged it for a teammate to "
                "review. Nothing has been refunded yet.",
                request_id=req.request_id,
            )

        # 2. Recompute from the current ledger.
        payments = payment_service.list_order_payments(db, order_id)
        ledger = list_order_refunds(db, order_id)
        new, done = compute_remedy(order, payments, ledger, wanted, cold_reported)

        if not new:
            if done:
                earlier = [_refund_dict(r) for r in done]
                return _outcome(
                    "already_issued",
                    _issued_reply(earlier, prefix="This refund was already issued"),
                    refunds=earlier,
                )
            return _outcome(
                "no_eligible_refund",
                "I checked your order and payments, and there's no amount still owed "
                "under our refund policy. Nothing has been refunded.",
            )

        lines = [asdict(line) for line in new]
        total = sum(line.amount_inr for line in new)

        # A repeat of a request that is already waiting for a person: reuse it.
        for waiting in list_open_requests(db, customer_id, order_id):
            if waiting.lines == lines:
                return _pending_outcome(waiting)

        # 3 + 4. Limits. Nothing is written to the ledger unless both pass.
        if total > AUTO_LIMIT_INR:
            status = "pending_approval"
        elif _entries_today(db, customer_id) + len(new) > DAILY_ENTRY_LIMIT:
            status = "pending_review"
        else:
            status = "executed"

        req = _create_request(
            db,
            request_key=request_key,
            customer_id=customer_id,
            order_id=order_id,
            case_id=case_id,
            lines=lines,
            total_inr=total,
            status=status,
        )
        if status != "executed":
            return _pending_outcome(req)

        # 5. Write every line in this one transaction.
        written = _write_lines(db, req, new)
        request_id = req.request_id
        earlier = [_refund_dict(r) for r in done]
    # Transaction committed here. Only now may we report success.
    return _outcome(
        "issued",
        _issued_reply(written + earlier),
        refunds=written,
        request_id=request_id,
        amount_inr=total,
    )


# --------------------------------------------------------------------------------------
# Human decision (called by the approval API)
# --------------------------------------------------------------------------------------
def decide_refund_request(
    db: Session,
    request_id: int,
    decision: str,
    reviewer_id: str,
    expected_total_inr: int,
) -> dict[str, Any]:
    """Approve or reject a pending_approval request.

    reviewer_id is the authenticated reviewer (from config), never the agent or the customer.
    expected_total_inr is the total the reviewer saw; a decision only applies to that exact
    proposal. Raises NotFoundError / ConflictError / BadRequestError when it can't be decided.
    """
    if decision not in {"approve", "reject"}:
        raise BadRequestError("Decision must be approve or reject.")

    with db.begin():
        req = db.scalar(
            select(RefundRequest)
            .where(RefundRequest.request_id == request_id)
            .with_for_update()
        )
        if req is None:
            raise NotFoundError("Refund request not found.")
        if req.status != "pending_approval":
            raise ConflictError(f"Request is {req.status}, not pending_approval.")
        if req.total_inr != expected_total_inr:
            raise ConflictError(
                f"The proposal is {format_inr(req.total_inr)}, not "
                f"{format_inr(expected_total_inr)}. Review the current proposal and decide again."
            )

        customer_service.lock_customer(db, req.customer_id)
        req.decided_by = reviewer_id

        if decision == "reject":
            req.status = "rejected"
            _sync_case(db, req, reviewer_id, outcome="refund declined by the reviewer")
            return _outcome(
                "rejected",
                "Our team reviewed your refund request and declined it. "
                "Nothing has been refunded.",
                request_id=request_id,
            )

        # Approval authorises THIS proposal only: recompute and compare before paying.
        order = order_service.get_order(db, req.order_id)
        payments = payment_service.list_order_payments(db, req.order_id)
        ledger = list_order_refunds(db, req.order_id)
        rules = {line["rule"] for line in req.lines}
        cold = any("cold_reported" in (line.get("basis") or "") for line in req.lines)
        new, _ = compute_remedy(order, payments, ledger, rules, cold)

        if [asdict(line) for line in new] != req.lines:
            req.status = "stale"  # the ledger changed since the proposal
            _sync_case(db, req, reviewer_id, outcome=None)
            return _outcome(
                "stale",
                "The order changed since this was proposed. A new request is needed.",
                request_id=request_id,
            )
        if _entries_today(db, req.customer_id) + len(new) > DAILY_ENTRY_LIMIT:
            req.status = "pending_review"  # approval cannot override the daily limit
            return _pending_outcome(req)

        written = _write_lines(db, req, new)
        req.status = "executed"
        refs = ", ".join(r["txn_ref"] for r in written)
        _sync_case(db, req, reviewer_id, outcome=f"refunded ({refs})")
    return _outcome(
        "issued",
        _issued_reply(written),
        refunds=written,
        request_id=request_id,
        amount_inr=sum(r["amount_inr"] for r in written),
    )


# --------------------------------------------------------------------------------------
# Read-only queries (for the API)
# --------------------------------------------------------------------------------------
def already_issued_outcome(refunds: list[Refunds]) -> dict[str, Any]:
    """The outcome to report when refunds already exist and nothing new is owed."""
    paid = [_refund_dict(r) for r in refunds]
    return _outcome(
        "already_issued",
        _issued_reply(paid, prefix="This refund was already issued"),
        refunds=paid,
    )


def list_ledger(db: Session, limit: int = 100) -> list[Refunds]:
    """Every refund entry (money that really moved), newest first."""
    stmt = select(Refunds).order_by(Refunds.refund_id.desc()).limit(limit)
    return list(db.scalars(stmt).all())


def list_refund_requests(db: Session, limit: int = 50) -> list[RefundRequest]:
    """Every refund request, newest first, whatever its status."""
    stmt = select(RefundRequest).order_by(RefundRequest.request_id.desc()).limit(limit)
    return list(db.scalars(stmt).all())


def list_pending_approvals(db: Session) -> list[RefundRequest]:
    """Requests waiting for a person to approve or reject, oldest first."""
    stmt = (
        select(RefundRequest)
        .where(RefundRequest.status == "pending_approval")
        .order_by(RefundRequest.created_at)
    )
    return list(db.scalars(stmt).all())


# --------------------------------------------------------------------------------------
# Private helpers
# --------------------------------------------------------------------------------------
_RULE_ISSUES = {"R1": {"duplicate_charge"}, "R2": {"late_delivery", "cold_food"}}


def _sync_case(db: Session, req: RefundRequest, reviewer_id: str, *, outcome: str | None) -> None:
    """Carry a reviewer's decision into the request's case, in the same transaction.

    outcome=None (a stale proposal) leaves the issues with the reviewer and only records the
    decision; otherwise every issue the request covered is resolved with that outcome.
    """
    if req.case_id is None:
        return
    case = case_service.lock_case(db, req.case_id)
    if case is None:
        return
    covered = set().union(*(_RULE_ISSUES.get(line.get("rule"), set()) for line in req.lines))
    issue_ids = [i["issue_id"] for i in case.issues if i["type"] in covered and i["status"] == "needs_human"]
    case_service.record_event(db, case.case_id, agent="human_reviewer", event_type="refund_decision",
                              payload={"request_id": req.request_id, "status": req.status,
                                       "reviewer": reviewer_id, "issue_ids": issue_ids})
    if outcome is not None:
        for issue_id in issue_ids:
            case_service.resolve_issue(db, case, issue_id, outcome=outcome, agent="human_reviewer")
def list_order_refunds(db: Session, order_id: int) -> list[Refunds]:
    """Refund entries already written for one order, oldest first."""
    stmt = select(Refunds).where(Refunds.order_id == order_id).order_by(Refunds.refund_id)
    return list(db.scalars(stmt).all())


def _get_request_by_key(db: Session, request_key: str) -> RefundRequest | None:
    stmt = select(RefundRequest).where(RefundRequest.request_key == request_key)
    return db.scalar(stmt)


def list_open_requests(db: Session, customer_id: int, order_id: int) -> list[RefundRequest]:
    """Requests for this customer's order still waiting for a person."""
    stmt = select(RefundRequest).where(
        RefundRequest.customer_id == customer_id,
        RefundRequest.order_id == order_id,
        RefundRequest.status.in_(OPEN_STATUSES),
    )
    return list(db.scalars(stmt).all())


def _create_request(db: Session, **fields: Any) -> RefundRequest:
    req = RefundRequest(**fields)
    db.add(req)
    db.flush()  # assigns request_id
    return req


def _entries_today(db: Session, customer_id: int) -> int:
    stmt = (
        select(func.count())
        .select_from(Refunds)
        .where(Refunds.customer_id == customer_id, Refunds.created_at >= start_of_today())
    )
    return db.scalar(stmt) or 0


def _write_lines(db: Session, req: RefundRequest, lines: list[Line]) -> list[dict[str, Any]]:
    rows = [
        Refunds(
            request_id=req.request_id,
            customer_id=req.customer_id,
            order_id=req.order_id,
            rule=line.rule,
            payment_id=line.payment_id,
            amount_inr=line.amount_inr,
            idem_key=line.idem_key,
            txn_reference=new_txn_reference(),
        )
        for line in lines
    ]
    db.add_all(rows)
    db.flush()  # a unique idem_key violation raises here, before commit
    return [_refund_dict(r) for r in rows]


def _request_state(db: Session, req: RefundRequest) -> dict[str, Any]:
    """The stored outcome of a request, for a replay of the same ticket."""
    if req.status == "executed":
        stmt = select(Refunds).where(Refunds.request_id == req.request_id)
        refunds = [_refund_dict(r) for r in db.scalars(stmt).all()]
        return _outcome(
            "already_issued",
            _issued_reply(refunds, prefix="This refund was already issued"),
            refunds=refunds,
            request_id=req.request_id,
        )
    if req.status in OPEN_STATUSES:
        if req.total_inr == 0:  # a request routed to a person, not a computed refund
            return _outcome(
                "needs_human",
                "I've logged this for a teammate to review. Nothing has been refunded yet.",
                request_id=req.request_id,
            )
        return _pending_outcome(req)
    return _outcome(
        req.status,
        f"This refund request was {req.status}. Nothing new has been refunded.",
        request_id=req.request_id,
    )


def _pending_outcome(req: RefundRequest) -> dict[str, Any]:
    who = "approval from our team" if req.status == "pending_approval" else "a review by our team"
    return _outcome(
        req.status,
        f"Your refund of {format_inr(req.total_inr)} needs {who} before it can be paid. "
        "Nothing has been refunded yet.",
        request_id=req.request_id,
        amount_inr=req.total_inr,
    )


def _refund_dict(r: Any) -> dict[str, Any]:
    if isinstance(r, dict):
        return r
    return {
        "rule": r.rule,
        "amount_inr": r.amount_inr,
        "txn_ref": r.txn_reference,
        "order_id": r.order_id,
        "payment_id": r.payment_id,
    }


def _issued_reply(refunds: list[dict[str, Any]], prefix: str = "I've refunded") -> str:
    parts = [
        f"{format_inr(r['amount_inr'])} under {r['rule']} (ref {r['txn_ref']})" for r in refunds
    ]
    total = sum(r["amount_inr"] for r in refunds)
    tail = f", {format_inr(total)} in total" if len(refunds) > 1 else ""
    return f"{prefix}: " + "; ".join(parts) + tail + "."


def _outcome(status: str, customer_reply: str, **extra: Any) -> dict[str, Any]:
    return {"status": status, "customer_reply": customer_reply, **extra}
