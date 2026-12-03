import logging

from sqlalchemy.exc import SQLAlchemyError

from app.database import session as db_session
from app.services import order_service
from app.utils import to_iso

logger = logging.getLogger(__name__)


def get_order_details(customer_id: int, order_id: int) -> dict:
    """Look up one order for a customer (read-only).

    Args:
        customer_id: The customer's numeric ID, as given by the customer.
        order_id: The numeric order ID the customer asked about, e.g. 4471.

    Returns:
        A dict with a "status" of "success", "not_found" or "unavailable".
        On success it also has the order's total_inr, promised_at, delivered_at and note.
    """
    try:
        with db_session.SessionLocal() as db:
            # The order must belong to this customer, otherwise it counts as not found.
            order = order_service.get_customer_order(db, customer_id, order_id)
            if order is None:
                return {
                    "status": "not_found",
                    "message": "No order with that ID was found for this customer.",
                }
            return {
                "status": "success",
                "order_id": order.order_id,
                "total_inr": order.total_inr,
                "promised_at": to_iso(order.promised_at),
                "delivered_at": to_iso(order.delivered_at),
                "note": order.note,
            }
    except SQLAlchemyError:
        logger.exception("Order lookup failed")
        return {"status": "unavailable", "message": "Order records are temporarily unavailable."}
