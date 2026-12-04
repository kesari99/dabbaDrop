"""Tools for the Order and Delivery Specialist (Phase 3).

The specialist can read the delivery record of the case's order and record the customer's
food-quality report. It cannot pick the order, the customer or the case (they come from the
session), and it cannot write refunds. Lateness is computed here, not by the model, and a
cold-food report is only accepted when it quotes the customer's own message.
"""

import logging
import re
from datetime import timedelta

from google.adk.tools import ToolContext
from sqlalchemy.exc import SQLAlchemyError

from app.agent.tools.case_context import assigned_issues, bound_case
from app.core.exceptions import AppError
from app.database import session as db_session
from app.services import case_service, order_service
from app.utils import to_iso

logger = logging.getLogger(__name__)

AGENT = "delivery_specialist"
LATE_THRESHOLD = timedelta(minutes=30)  # strictly more than this counts as late (R2)
_COLD_WORDS = re.compile(r"\b(cold|chilled|lukewarm|not hot|not warm|freezing|frozen|stone cold)\b", re.I)


def get_delivery_record(tool_context: ToolContext) -> dict:
    """Read the delivery record of this case's order and record the lateness finding.

    The order, customer and case are fixed by the system. Lateness is computed from the
    promised and delivered times: strictly more than 30 minutes late counts as late.

    Returns:
        A dict with "status" ("success", "not_found", "no_order" or "unavailable"). On success:
        order_id, promised_at, delivered_at, minutes_late (negative means early),
        late_over_30_min, the issues assigned to you (issue_id, type, customer_text) and
        recorded_findings (issue IDs given a finding: lateness for late_delivery, and
        "no report yet" for cold_food until record_food_quality_report saves one).
    """
    try:
        with db_session.SessionLocal() as db, db.begin():
            case = bound_case(db, tool_context)
            if case is None:
                return {"status": "not_found", "message": "No case for this customer."}
            if case.order_id is None:
                return {"status": "no_order", "message": "The order is not verified yet."}
            order = order_service.get_customer_order(db, case.customer_id, case.order_id)
            if order is None or order.promised_at is None or order.delivered_at is None:
                return {"status": "unavailable", "message": "The delivery record is incomplete."}

            delta = order.delivered_at - order.promised_at
            minutes_late = int(delta.total_seconds() // 60)
            late = delta > LATE_THRESHOLD
            recorded = []
            for issue in assigned_issues(case, AGENT, "late_delivery"):
                case_service.record_finding(
                    db, case, issue["issue_id"],
                    agent=AGENT,
                    finding={"minutes_late": minutes_late, "late_over_30_min": late},
                    evidence_refs=[f"order:{order.order_id}"],
                    recommendation="R2" if late else "none",
                )
                recorded.append(issue["issue_id"])
            # Every cold_food issue gets a finding now, so none is left open. A report this
            # customer already made about this order on an earlier case is reused, not recorded
            # again. Otherwise it stays at "no R2" until record_food_quality_report saves the
            # customer's own words.
            for issue in assigned_issues(case, AGENT, "cold_food"):
                if issue.get("customer_report"):
                    continue  # already reported: keep the R2 finding
                existing = case_service.find_order_quality_report(
                    db, customer_id=case.customer_id, order_id=order.order_id, exclude_case_id=case.case_id)
                if existing:
                    _reuse(db, case, issue["issue_id"], existing)
                else:
                    case_service.record_finding(
                        db, case, issue["issue_id"],
                        agent=AGENT,
                        finding={"cold_reported": False},
                        evidence_refs=[],
                        recommendation="none",
                    )
                recorded.append(issue["issue_id"])
            return {
                "status": "success",
                "order_id": order.order_id,
                "promised_at": to_iso(order.promised_at),
                "delivered_at": to_iso(order.delivered_at),
                "minutes_late": minutes_late,
                "late_over_30_min": late,
                "assigned_issues": [
                    {"issue_id": i["issue_id"], "type": i["type"], "customer_text": i.get("customer_text")}
                    for i in assigned_issues(case, AGENT)
                ],
                "recorded_findings": recorded,
            }
    except AppError as exc:
        return {"status": "rejected", "message": exc.detail}
    except SQLAlchemyError:
        logger.exception("Delivery lookup failed")
        return {"status": "unavailable", "message": "Delivery records are temporarily unavailable."}


def record_food_quality_report(issue_id: str, report_text: str, tool_context: ToolContext) -> dict:
    """Record the customer's own report that the food arrived cold, for one cold_food issue.

    Args:
        issue_id: The cold_food issue assigned to you, e.g. "I3".
        report_text: The customer's exact words about the food, copied from their message,
            e.g. "it was cold". Text that is not in the customer's message is rejected.

    Returns:
        A dict with "status" ("recorded", "reused", "already_recorded", "rejected" or
        "unavailable") and the R2 recommendation. "reused" means the customer already reported
        cold food for this order on an earlier case and that report is linked instead of a
        second one. An order note is not the customer's report.
    """
    quote = " ".join(report_text.split())
    message = " ".join(str(tool_context.state.get("customer_message") or "").split())
    if not quote or quote.lower().strip(" .,!") not in message.lower():
        return {"status": "rejected",
                "message": "Quote the customer's own words from this conversation exactly."}
    if not _COLD_WORDS.search(quote):
        return {"status": "rejected", "message": "That quote does not report cold food."}
    try:
        with db_session.SessionLocal() as db, db.begin():
            case = bound_case(db, tool_context)
            if case is None:
                return {"status": "rejected", "message": "No case for this customer."}
            issue = case_service.get_issue(case, issue_id)
            if issue["type"] != "cold_food" or issue.get("assigned_to") != AGENT:
                return {"status": "rejected",
                        "message": f"Issue {issue_id} is not a cold_food issue assigned to you."}
            if issue.get("customer_report"):
                # Already on record (for example reused from an earlier case): don't record twice.
                return {"status": "already_recorded", "issue_id": issue_id, "recommendation": "R2",
                        "report": issue["customer_report"]}
            existing = case_service.find_order_quality_report(
                db, customer_id=case.customer_id, order_id=case.order_id, exclude_case_id=case.case_id)
            if existing:
                _reuse(db, case, issue_id, existing)
                return {"status": "reused", "issue_id": issue_id, "recommendation": "R2",
                        "reused_from": f"case:{existing['case_id']}/{existing['issue_id']}"}
            case_service.record_quality_report(db, case, issue_id, quote, agent=AGENT)
            case_service.record_finding(
                db, case, issue_id,
                agent=AGENT,
                finding={"cold_reported": True, "report": quote},
                evidence_refs=[f"report:{issue_id}"],
                recommendation="R2",
            )
            return {"status": "recorded", "issue_id": issue_id, "recommendation": "R2"}
    except AppError as exc:
        return {"status": "rejected", "message": exc.detail}
    except SQLAlchemyError:
        logger.exception("Recording the food-quality report failed")
        return {"status": "unavailable", "message": "The report could not be saved right now."}


def _reuse(db, case, issue_id: str, existing: dict) -> None:
    """Link a cold_food issue to the customer's earlier report on the same order."""
    source = f"case:{existing['case_id']}/{existing['issue_id']}"
    case_service.reuse_quality_report(db, case, issue_id, existing, agent=AGENT)
    case_service.record_finding(
        db, case, issue_id,
        agent=AGENT,
        finding={"cold_reported": True, "report": existing["report"], "reused_from": source},
        evidence_refs=[f"report:{source}"],
        recommendation="R2",
    )
