import logging

from google.adk.tools import ToolContext
from sqlalchemy.exc import SQLAlchemyError

from app.database import session as db_session
from app.services import refund_service

logger = logging.getLogger(__name__)


def submit_refund_request(
    order_id: int,
    rules: list[str],
    customer_reported_cold: bool,
    tool_context: ToolContext,
) -> dict:
    """Ask DabbaDrop's refund workflow to pay a policy refund for one order.

    Args:
        order_id: The order you investigated.
        rules: "R1" for a verified duplicate charge, "R2" for late (>30 min) or cold food.
            Put both in one call when both apply. For any other remedy (goodwill credit,
            a specific amount, compensation) pass ["OTHER"] so a person handles it.
        customer_reported_cold: True only if the customer said in this conversation that
            the food arrived cold.

    You cannot set amounts, payment IDs or the customer. The workflow recomputes everything
    from the ledger and returns a status plus customer_reply. Only status "issued" or
    "already_issued" with txn_ref values means money moved.
    """
    if not tool_context.state.get("refund_requested"):
        # The backend found no refund request in the customer's message. Nothing is written or
        # logged, and the result is not used for the customer reply.
        return {
            "status": "not_requested",
            "message": "The customer did not ask for a refund. Do not request one; "
            "report the finding instead.",
        }

    customer_id = tool_context.state.get("customer_id")  # bound by the backend, never the model
    if customer_id is None:
        result = {
            "status": "blocked",
            "customer_reply": "I can't process a refund until I know which account this is. "
            "Please select your account and ask again. Nothing has been refunded.",
        }
    else:
        try:
            with db_session.SessionLocal() as db:
                result = refund_service.process_refund_request(
                    db,
                    customer_id=int(customer_id),
                    order_id=order_id,
                    rules=list(rules),
                    cold_reported=customer_reported_cold,
                    request_key=tool_context.state["refund_request_key"],  # bound by the backend
                )
        except SQLAlchemyError:
            logger.exception("Refund workflow failed")
            result = {
                "status": "unavailable",
                "customer_reply": "I couldn't process the refund just now. "
                "Nothing has been refunded. Please try again shortly.",
            }
    # The investigation service replies from these results, not from the model's prose.
    tool_context.state["refund_results"] = [*tool_context.state.get("refund_results", []), result]
    return result
