import logging

from google.adk.tools import ToolContext
from sqlalchemy.exc import SQLAlchemyError

from app.agent.tools.lookup_guard import previous_failure, remember_failure
from app.core.faults import faults
from app.database import session as db_session
from app.services import order_service, payment_service, refund_service

logger = logging.getLogger(__name__)


def get_payment_details(order_id: int, tool_context: ToolContext) -> dict:
    """List the payment ledger for one of a customer's orders: charges, reversals and refunds (read-only).

    Args:
        order_id: The same numeric order ID that was passed to get_order_details.

    Returns:
        A dict with a "status" of "success", "not_found", "unavailable" or
        "unauthenticated" (no customer is signed in).
        On success, "payments" lists payment_id, kind ("charge" or "reversal"),
        amount_inr and ref_payment_id. An empty list means the lookup worked and
        there are no payments, which is different from "unavailable".
        "refunds" lists refunds already paid for the order (rule, amount_inr, txn_ref,
        payment_id), and "pending_refund_requests" lists refunds waiting for a person
        (request_id, status, total_inr). Use them to tell the customer what was already
        refunded; never request the same refund again.
        Do not call it again for an order whose lookup already failed.
    """
    # The customer comes from the session set by the backend, never from the model.
    customer_id = tool_context.state.get("customer_id")
    if customer_id is None:
        return {"status": "unauthenticated", "message": "No customer is signed in."}
    earlier = previous_failure(tool_context, "get_payment_details", order_id)
    if earlier is not None:
        return earlier
    return remember_failure(
        tool_context, "get_payment_details", order_id, _lookup(int(customer_id), order_id)
    )


def _lookup(customer_id: int, order_id: int) -> dict:
    if faults.payment_lookup_unavailable:  # demo switch, see app/core/faults.py
        return {"status": "unavailable", "message": "Payment records are temporarily unavailable."}
    try:
        with db_session.SessionLocal() as db:
            if order_service.get_customer_order(db, customer_id, order_id) is None:
                return {
                    "status": "not_found",
                    "message": "No order with that ID was found for this customer.",
                }
            payments = payment_service.list_order_payments(db, order_id)
            refunds = refund_service.list_order_refunds(db, order_id)
            waiting = refund_service.list_open_requests(db, customer_id, order_id)
            return {
                "status": "success",
                "order_id": order_id,
                "payments": [
                    {
                        "payment_id": p.payment_id,
                        "kind": p.kind,
                        "amount_inr": p.amount_inr,
                        "ref_payment_id": p.ref_payment_id,
                    }
                    for p in payments
                ],
                "refunds": [
                    {
                        "rule": r.rule,
                        "amount_inr": r.amount_inr,
                        "txn_ref": r.txn_reference,
                        "payment_id": r.payment_id,
                    }
                    for r in refunds
                ],
                "pending_refund_requests": [
                    {"request_id": w.request_id, "status": w.status, "total_inr": w.total_inr}
                    for w in waiting
                    if w.total_inr > 0  # ₹0 entries are requests routed to a person, not refunds
                ],
            }
    except SQLAlchemyError:
        logger.exception("Payment lookup failed")
        return {"status": "unavailable", "message": "Payment records are temporarily unavailable."}
