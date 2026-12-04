"""Tools and handoff callbacks for the Front Desk (Phase 3).

The front desk identifies the issues, hands each to its specialist, asks for clarification
and can open a human handoff. It has no refund tool. Everything it decides is checked here:
the order must be the customer's and must appear in their message, an issue can only go to
the specialist that owns its type, and billing only receives work after delivery has finished.
Every handoff is recorded on the case before the specialist runs.
"""

import logging
import re
from typing import Any, Literal

from google.adk.tools import BaseTool, ToolContext
from sqlalchemy.exc import SQLAlchemyError

from app.agent.tools.case_context import bound_case
from app.core.exceptions import AppError, NotFoundError
from app.database import session as db_session
from app.schemas import ReportedIssue
from app.services import case_service
from app.utils import is_plain_refund_talk

logger = logging.getLogger(__name__)

AGENT = "front_desk"
SPECIALIST_TOOLS = {"delivery_specialist", "billing_specialist"}
DELIVERY_TYPES = {"late_delivery", "cold_food"}


def record_issues(order_id: int, issues: list[ReportedIssue], tool_context: ToolContext) -> dict:
    """Record the order and every problem found in the customer's message, in one call.

    Args:
        order_id: The order number the customer gave in their message, e.g. 4471.
        issues: One entry per problem: type (duplicate_charge, late_delivery, cold_food or
            other) and customer_text (the customer's own words for it).

    Returns:
        A dict with "status" ("recorded", "rejected" or "unavailable"). When recorded, each
        issue with its issue_id and the specialist that owns it ("delivery_specialist",
        "billing_specialist", or "human" for other).
    """
    message = str(tool_context.state.get("customer_message") or "")
    known_order = tool_context.state.get("case_order_id")  # a follow-up on a case with an order
    if int(order_id) != known_order and not re.search(rf"\b{int(order_id)}\b", message):
        return {"status": "rejected",
                "message": "That order number is not in the customer's message. Ask the customer "
                           "for the order number with request_clarification."}
    reported = [i if isinstance(i, ReportedIssue) else ReportedIssue.model_validate(i) for i in issues]
    # Wanting or refusing a refund is about the other problems, not a problem of its own.
    ignored = [i.customer_text for i in reported if i.type == "other" and is_plain_refund_talk(i.customer_text)]
    if ignored and any(i.type != "other" for i in reported):
        reported = [i for i in reported if i.customer_text not in ignored]
    else:
        ignored = []
    if not reported:
        return {"status": "rejected", "message": "No issues given."}
    try:
        with db_session.SessionLocal() as db, db.begin():
            case = bound_case(db, tool_context)
            if case is None:
                return {"status": "rejected", "message": "No case for this customer."}
            case_service.set_case_order(db, case, int(order_id), agent=AGENT)
            case_service.add_issues(db, case, [i.model_dump() for i in reported], agent=AGENT)
            return {
                "status": "recorded",
                "case_id": case.case_id,
                "order_id": case.order_id,
                "issues": [
                    {"issue_id": i["issue_id"], "type": i["type"], "status": i["status"],
                     "owner": case_service.SPECIALIST_FOR.get(i["type"], "human")}
                    for i in case.issues
                ],
                "not_recorded": [
                    {"customer_text": t, "why": "wanting or refusing a refund is not a separate issue"}
                    for t in ignored
                ],
            }
    except NotFoundError as exc:
        # Someone else's order or no such order: same answer, nothing leaks. Remembered so the
        # reply says so, whatever the model does next.
        tool_context.state["order_not_found"] = int(order_id)
        return {"status": "rejected", "message": exc.detail}
    except AppError as exc:
        return {"status": "rejected", "message": exc.detail}
    except SQLAlchemyError:
        logger.exception("Recording issues failed")
        return {"status": "unavailable", "message": "The case could not be updated right now."}


def request_clarification(
    missing: Literal["order_number", "issue_details"], tool_context: ToolContext
) -> dict:
    """Ask the customer for missing information. The system writes the question itself.

    Args:
        missing: "order_number" if the order number is missing or unclear, "issue_details" if
            it is unclear what went wrong.
    """
    if missing == "order_number" and tool_context.state.get("case_order_id") is not None:
        return {"status": "rejected",
                "message": f"This case is already about order {tool_context.state['case_order_id']}; "
                           "do not ask for it."}
    try:
        with db_session.SessionLocal() as db, db.begin():
            case = bound_case(db, tool_context)
            if case is None:
                return {"status": "rejected", "message": "No case for this customer."}
            open_ids = [i["issue_id"] for i in case_service.unsettled_issues(case)]
            case_service.request_clarification(db, case, open_ids, missing, agent=AGENT)
            case_service.refresh_status(case)
            if not open_ids:
                case.status = "waiting_customer"
    except SQLAlchemyError:
        logger.exception("Recording the clarification failed")
        return {"status": "unavailable"}
    tool_context.state["clarification"] = missing
    return {"status": "recorded", "missing": missing}


def open_human_handoff(issue_id: str, reason: str, tool_context: ToolContext) -> dict:
    """Hand one issue to the human reviewer, e.g. a request outside the refund policy.

    Args:
        issue_id: The issue to hand over, e.g. "I1".
        reason: A short internal note for the reviewer. It is not shown to the customer.
    """
    try:
        with db_session.SessionLocal() as db, db.begin():
            case = bound_case(db, tool_context)
            if case is None:
                return {"status": "rejected", "message": "No case for this customer."}
            case_service.hand_to_human(db, case, issue_id, reason=reason[:300], agent=AGENT)
            return {"status": "handed_to_human", "issue_id": issue_id}
    except AppError as exc:
        return {"status": "rejected", "message": exc.detail}
    except SQLAlchemyError:
        logger.exception("Opening the human handoff failed")
        return {"status": "unavailable"}


# --------------------------------------------------------------------------------------
# Handoff callbacks (run by ADK around the front desk's tool calls)
# --------------------------------------------------------------------------------------
def before_specialist_handoff(
    tool: BaseTool, args: dict[str, Any], tool_context: ToolContext
) -> dict | None:
    """Check and record a handoff before the specialist runs. A returned dict blocks it."""
    if tool.name not in SPECIALIST_TOOLS:
        return None
    issue_ids = [str(i) for i in (args.get("issue_ids") or [])]
    try:
        with db_session.SessionLocal() as db, db.begin():
            case = bound_case(db, tool_context)
            if case is None:
                return {"status": "rejected", "message": "No case for this customer."}
            if tool.name == "billing_specialist":
                unfinished = [i["issue_id"] for i in case.issues
                              if i["type"] in DELIVERY_TYPES and i["status"] in {"open", "assigned"}]
                if unfinished:
                    return {"status": "rejected",
                            "message": f"Hand the delivery issues {unfinished} to delivery_specialist "
                                       "first; billing combines their findings."}
            by_id = {i["issue_id"]: i for i in case.issues}
            if tool.name == "billing_specialist":
                # Billing investigates duplicate charges and also receives finished delivery
                # issues, only to submit them in the one combined ticket.
                delivery = [i for i in issue_ids if by_id.get(i, {}).get("type") in DELIVERY_TYPES]
                own = [i for i in issue_ids if i not in delivery]
                if delivery:
                    case_service.hand_for_submission(db, case, delivery, agent=AGENT)
                if own:
                    case_service.assign_issues(db, case, own, tool.name, agent=AGENT)
            else:
                # Validates routing (each issue only to its owner) and records the handoff event.
                case_service.assign_issues(db, case, issue_ids, tool.name, agent=AGENT)
    except AppError as exc:
        return {"status": "rejected", "message": exc.detail}
    except SQLAlchemyError:
        logger.exception("Recording the handoff failed")
        return {"status": "unavailable", "message": "The handoff could not be recorded."}
    tool_context.state["handoffs"] = [*tool_context.state.get("handoffs", []),
                                      {"to": tool.name, "issue_ids": issue_ids}]
    return None


def after_specialist_handoff(
    tool: BaseTool, args: dict[str, Any], tool_context: ToolContext, tool_response: dict
) -> dict | None:
    """Record what came back from the specialist: the handoff back to the front desk."""
    if tool.name not in SPECIALIST_TOOLS:
        return None
    issue_ids = [str(i) for i in (args.get("issue_ids") or [])]
    try:
        with db_session.SessionLocal() as db, db.begin():
            case = bound_case(db, tool_context)
            if case is None:
                return None
            packet = case_service.build_handoff(case, issue_ids, AGENT, action_status="returned")
            case_service.record_event(db, case.case_id, agent=tool.name, event_type="handoff_returned",
                                      payload=packet.model_dump())
    except (AppError, SQLAlchemyError):
        logger.exception("Recording the specialist's return failed")
    return None
