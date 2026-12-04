import logging

from google.adk.tools import ToolContext
from sqlalchemy.exc import SQLAlchemyError

from app.agent.tools.lookup_guard import previous_failure, remember_failure
from app.database import session as db_session
from app.services import order_service
from app.utils import to_iso

logger = logging.getLogger(__name__)


def get_order_details(order_id: int, tool_context: ToolContext) -> dict:
    """Look up one order for a customer (read-only).

    Args:
        order_id: The numeric order ID the customer asked about, e.g. 4471.

    Returns:
        A dict with a "status" of "success", "not_found", "unavailable" or
        "unauthenticated" (no customer is signed in).
        On success it also has the order's total_inr, promised_at, delivered_at and note.
        Do not call it again for an order whose lookup already failed.
    """
    # The customer comes from the session set by the backend, never from the model.
    customer_id = tool_context.state.get("customer_id")
    if customer_id is None:
        return {"status": "unauthenticated", "message": "No customer is signed in."}
    earlier = previous_failure(tool_context, "get_order_details", order_id)
    if earlier is not None:
        return earlier
    return remember_failure(
        tool_context, "get_order_details", order_id, _lookup(int(customer_id), order_id)
    )


def _lookup(customer_id: int, order_id: int) -> dict:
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
