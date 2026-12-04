"""Tools for the Billing Specialist (Phase 3).

The specialist reads the case's charges and prior refunds, and submits ONE combined refund
ticket for the case to the Phase 2 refund workflow. The model never chooses the rules,
amounts, order or customer: the ticket is built here from the verified findings on the case
(R1 from the billing finding, R2 from the delivery specialist's evidence), and the workflow
recomputes every amount from the ledger.
"""

import logging
from typing import Any

from google.adk.tools import ToolContext
from sqlalchemy.exc import SQLAlchemyError

from app.agent.tools.case_context import assigned_issues, bound_case
from app.core.exceptions import AppError
from app.core.faults import faults
from app.database import session as db_session
from app.services import case_service, order_service, payment_service, refund_service

logger = logging.getLogger(__name__)

AGENT = "billing_specialist"
DELIVERY_TYPES = {"late_delivery", "cold_food"}
IN_PROGRESS = {"open", "assigned"}


def get_billing_record(tool_context: ToolContext) -> dict:
    """Read the charges, reversals and prior refunds of this case's order, and record the finding.

    The order, customer and case are fixed by the system. The extra charge is computed here:
    net paid (charges minus reversals) minus the order total.

    Returns:
        A dict with "status" ("success", "not_found", "no_order" or "unavailable"). On success:
        order_id, order_total_inr, payments, prior_refunds, extra_charge_inr,
        already_refunded_r1_inr and recorded_findings (duplicate_charge issue IDs whose finding
        was saved, with recommendation R1 or none).
    """
    if faults.payment_lookup_unavailable:  # demo switch, see app/core/faults.py
        tool_context.state["payment_records_unavailable"] = True
        return {"status": "unavailable", "message": "Payment records are temporarily unavailable. "
                "Do not retry; the duplicate charge cannot be verified yet."}
    try:
        with db_session.SessionLocal() as db, db.begin():
            case = bound_case(db, tool_context)
            if case is None:
                return {"status": "not_found", "message": "No case for this customer."}
            if case.order_id is None:
                return {"status": "no_order", "message": "The order is not verified yet."}
            order = order_service.get_customer_order(db, case.customer_id, case.order_id)
            if order is None:
                return {"status": "not_found", "message": "No order for this customer."}

            payments = payment_service.list_order_payments(db, order.order_id)
            prior = refund_service.list_order_refunds(db, order.order_id)
            charged = sum(p.amount_inr for p in payments if p.kind == "charge")
            reversed_ = sum(p.amount_inr for p in payments if p.kind == "reversal")
            extra = max(charged - reversed_ - order.total_inr, 0)
            r1_refunded = sum(r.amount_inr for r in prior if r.rule == "R1")
            evidence = [f"order:{order.order_id}"] + [f"payment:{p.payment_id}" for p in payments]

            recorded = []
            for issue in assigned_issues(case, AGENT, "duplicate_charge"):
                case_service.record_finding(
                    db, case, issue["issue_id"],
                    agent=AGENT,
                    finding={
                        "order_total_inr": order.total_inr,
                        "charges": sum(1 for p in payments if p.kind == "charge"),
                        "net_paid_inr": charged - reversed_,
                        "extra_charge_inr": extra,
                        "already_refunded_r1_inr": r1_refunded,
                        "already_refunded_r1_refs": [r.txn_reference for r in prior if r.rule == "R1"],
                    },
                    evidence_refs=evidence,
                    recommendation="R1" if extra > r1_refunded else "none",
                )
                recorded.append(issue["issue_id"])
            return {
                "status": "success",
                "order_id": order.order_id,
                "order_total_inr": order.total_inr,
                "payments": [
                    {"payment_id": p.payment_id, "kind": p.kind, "amount_inr": p.amount_inr,
                     "ref_payment_id": p.ref_payment_id}
                    for p in payments
                ],
                "prior_refunds": [
                    {"rule": r.rule, "amount_inr": r.amount_inr, "txn_ref": r.txn_reference}
                    for r in prior
                ],
                "extra_charge_inr": extra,
                "already_refunded_r1_inr": r1_refunded,
                "recorded_findings": recorded,
            }
    except AppError as exc:
        return {"status": "rejected", "message": exc.detail}
    except SQLAlchemyError:
        logger.exception("Billing lookup failed")
        tool_context.state["payment_records_unavailable"] = True
        return {"status": "unavailable", "message": "Payment records are temporarily unavailable."}


def submit_case_refund(tool_context: ToolContext) -> dict:
    """Submit one refund ticket for the whole case to the refund workflow.

    Takes no arguments: the ticket is built from the verified findings on the case. R1 comes
    from your duplicate-charge finding; one R2 line comes from the delivery specialist's
    late or cold-food evidence. Call it once, after get_billing_record, and only after the
    delivery specialist has finished with any delivery issues on the case.

    Returns:
        The workflow's result: "status" (issued, already_issued, pending_approval,
        pending_review, no_eligible_refund, blocked, unavailable), "customer_reply", and for a
        payment the refunds with their txn_ref. Also "not_requested" when the customer did not
        ask for a remedy, or "waiting_for_delivery" when delivery work is still in progress.
        Only "issued" or "already_issued" with txn_ref values means money moved.
    """
    if not tool_context.state.get("refund_requested"):
        return {"status": "not_requested",
                "message": "The customer did not ask for a remedy. Report the findings only."}
    ticket: dict[str, Any] = {"rules": set()}
    try:
        with db_session.SessionLocal() as db, db.begin():
            case = bound_case(db, tool_context)
            if case is None or case.order_id is None:
                return {"status": "blocked", "customer_reply": "I couldn't find that order on your account."}
            waiting = [i["issue_id"] for i in case.issues
                       if i["type"] in DELIVERY_TYPES and i["status"] in IN_PROGRESS]
            if waiting:
                return {"status": "waiting_for_delivery",
                        "message": f"Delivery issues {waiting} have no finding yet. The front desk "
                                   "must hand them to the delivery specialist first."}
            ticket = _build_ticket(case)
            for issue_id, outcome in ticket["not_eligible"]:
                case_service.resolve_issue(db, case, issue_id, outcome=outcome, agent=AGENT)
            case_id, customer_id, order_id = case.case_id, case.customer_id, case.order_id
            already_paid = case_service.list_case_refunds(db, case_id)
        if not ticket["rules"] and already_paid:
            # Nothing new is owed because this case was already refunded: say so, with the refs.
            result = refund_service.already_issued_outcome(already_paid)
        elif not ticket["rules"]:
            result = {"status": "no_eligible_refund",
                      "customer_reply": "I checked your order and there's no amount owed under our "
                                        "refund policy. Nothing has been refunded."}
        else:
            # A stable key per case and rule set: a retry of the same ticket returns the stored
            # outcome instead of creating a second request.
            key = f"case:{case_id}:" + "+".join(sorted(ticket["rules"]))
            with db_session.SessionLocal() as db:
                result = refund_service.process_refund_request(
                    db,
                    customer_id=customer_id,
                    order_id=order_id,
                    rules=sorted(ticket["rules"]),
                    cold_reported=ticket["cold_reported"],
                    request_key=key,
                    case_id=case_id,
                )
            with db_session.SessionLocal() as db, db.begin():
                case = case_service.lock_case(db, case_id)
                case_service.record_refund_result(db, case, ticket["covered"], result, agent=AGENT)
    except AppError as exc:
        return {"status": "rejected", "message": exc.detail}
    except SQLAlchemyError:
        logger.exception("Case refund failed")
        result = {"status": "unavailable", "customer_reply": "I couldn't process the refund just now. "
                  "Nothing has been refunded. Please try again shortly."}
    result = {**result, "rules": sorted(ticket["rules"])}
    # The runtime builds the customer reply from these results, never from model text.
    tool_context.state["refund_results"] = [*tool_context.state.get("refund_results", []), result]
    return result


def _build_ticket(case) -> dict[str, Any]:
    """Combine the case's verified findings into one ticket: which rules, which issues."""
    rules: set[str] = set()
    covered: list[str] = []
    not_eligible: list[tuple[str, str]] = []
    cold_reported = False
    for issue in case.issues:
        if issue["status"] != "investigated":
            continue
        rec = issue.get("recommendation")
        finding = issue.get("finding") or {}
        if issue["type"] == "duplicate_charge" and issue.get("assigned_to") == AGENT:
            if rec == "R1":
                rules.add("R1")
                covered.append(issue["issue_id"])
            elif finding.get("extra_charge_inr", 0) > 0 and finding.get("already_refunded_r1_refs"):
                refs = ", ".join(finding["already_refunded_r1_refs"])
                not_eligible.append((issue["issue_id"], f"already refunded on an earlier ticket ({refs})"))
            else:
                not_eligible.append((issue["issue_id"], "no extra charge to refund"))
        elif issue["type"] == "late_delivery":
            if rec == "R2" and finding.get("late_over_30_min"):
                rules.add("R2")
                covered.append(issue["issue_id"])
            else:
                not_eligible.append((issue["issue_id"], "not more than 30 minutes late"))
        elif issue["type"] == "cold_food":
            if rec == "R2" and issue.get("customer_report"):
                rules.add("R2")
                cold_reported = True
                covered.append(issue["issue_id"])
            else:
                not_eligible.append((issue["issue_id"], "no cold-food report from the customer"))
    return {"rules": rules, "covered": covered, "not_eligible": not_eligible,
            "cold_reported": cold_reported}
