"""Shared by the Phase 3 specialist tools: the case bound to this session.

The case and customer come from session state set by the backend, so a specialist can only
ever work on the case it was handed, for the customer who is signed in.
"""

from google.adk.tools import ToolContext
from sqlalchemy.orm import Session

from app.models import Case
from app.services import case_service


def bound_case(db: Session, tool_context: ToolContext) -> Case | None:
    """The session's case, locked for update, only if it belongs to the session's customer."""
    case_id = tool_context.state.get("case_id")
    customer_id = tool_context.state.get("customer_id")
    if case_id is None or customer_id is None:
        return None
    case = case_service.lock_case(db, int(case_id))
    if case is None or case.customer_id != int(customer_id):
        return None
    return case


def assigned_issues(case: Case, agent: str, issue_type: str | None = None) -> list[dict]:
    """Issues on the case that are handed to `agent` and still being worked on."""
    return [
        i for i in case.issues
        if i.get("assigned_to") == agent
        and i["status"] in {"assigned", "investigated"}
        and (issue_type is None or i["type"] == issue_type)
    ]
