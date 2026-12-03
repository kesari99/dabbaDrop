import logging

from sqlalchemy.exc import SQLAlchemyError

from app.core.faults import faults
from app.database import session as db_session
from app.services import order_service, payment_service

logger = logging.getLogger(__name__)


def get_payment_details(customer_id: int, order_id: int) -> dict:
    """List every payment record (charges and reversals) for one of a customer's orders (read-only).

    Args:
        customer_id: The customer's numeric ID, as given by the customer.
        order_id: The same numeric order ID that was passed to get_order_details.

    Returns:
        A dict with a "status" of "success", "not_found" or "unavailable".
        On success, "payments" lists payment_id, kind ("charge" or "reversal"),
        amount_inr and ref_payment_id. An empty list means the lookup worked and
        there are no payments, which is different from "unavailable".
    """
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
            }
    except SQLAlchemyError:
        logger.exception("Payment lookup failed")
        return {"status": "unavailable", "message": "Payment records are temporarily unavailable."}
