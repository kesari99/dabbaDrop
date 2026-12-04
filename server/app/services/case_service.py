"""Support cases (Phase 3): issues, handoffs, findings, owners and the case record.

A case is one customer ticket. The front desk splits the customer's message into issues,
hands each issue to the specialist that owns that kind of problem, and tracks it until it
has an outcome or a named owner. Every step is also written to `case_events`.

Transactions: these functions add and flush but never commit. The caller wraps a unit of
work in one transaction, e.g. `with SessionLocal() as db, db.begin(): ...`, so a state change
and its event are saved together or not at all.

JSONB: `Case.issues` is replaced with a new list on every change; editing it in place would
not be saved.
"""

from __future__ import annotations

import copy
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.models import Case, CaseEvent, RefundRequest, Refunds
from app.schemas import CaseIssue, HandoffPacket
from app.services import order_service

# Which specialist owns which kind of issue. The front desk may only hand an issue to its owner.
SPECIALIST_FOR: dict[str, str] = {
    "duplicate_charge": "billing_specialist",
    "late_delivery": "delivery_specialist",
    "cold_food": "delivery_specialist",
}
SPECIALISTS = {"billing_specialist", "delivery_specialist"}
SETTLED_STATUSES = {"resolved"}


# --------------------------------------------------------------------------------------
# Cases
# --------------------------------------------------------------------------------------
def create_case(db: Session, *, customer_id: int, order_id: int | None = None) -> Case:
    case = Case(customer_id=customer_id, status="open", issues=[])
    db.add(case)
    db.flush()  # assigns case_id
    record_event(db, case.case_id, agent="system", event_type="case_created",
                 payload={"customer_id": customer_id})
    if order_id is not None:
        set_case_order(db, case, order_id)
    return case


def get_case(db: Session, case_id: int) -> Case | None:
    stmt = select(Case).where(Case.case_id == case_id)
    return db.scalar(stmt)


def get_customer_case(db: Session, customer_id: int, case_id: int) -> Case | None:
    """The case only if it belongs to this customer. Someone else's case counts as missing."""
    stmt = select(Case).where(Case.case_id == case_id, Case.customer_id == customer_id)
    return db.scalar(stmt)


def lock_case(db: Session, case_id: int) -> Case | None:
    """SELECT ... FOR UPDATE, so two writers can't overwrite each other's issue list."""
    stmt = select(Case).where(Case.case_id == case_id).with_for_update()
    return db.scalar(stmt)


def list_customer_cases(db: Session, customer_id: int, limit: int = 20) -> list[Case]:
    stmt = (
        select(Case)
        .where(Case.customer_id == customer_id)
        .order_by(Case.case_id.desc())
        .limit(limit)
    )
    return list(db.scalars(stmt).all())


def set_case_order(db: Session, case: Case, order_id: int, *, agent: str = "front_desk") -> Case:
    """Attach the order after checking it belongs to the case's customer."""
    if order_service.get_customer_order(db, case.customer_id, order_id) is None:
        # Same answer for "doesn't exist" and "someone else's": nothing leaks.
        raise NotFoundError("Order not found for this customer.")
    if case.order_id is not None and case.order_id != order_id:
        raise ConflictError(f"Case {case.case_id} is already about order {case.order_id}.")
    if case.order_id != order_id:
        case.order_id = order_id
        record_event(db, case.case_id, agent=agent, event_type="order_verified",
                     payload={"order_id": order_id})
        db.flush()
    return case


# --------------------------------------------------------------------------------------
# Issues
# --------------------------------------------------------------------------------------
def add_issues(
    db: Session, case: Case, issues: list[dict[str, Any]], *, agent: str = "front_desk"
) -> list[dict[str, Any]]:
    """Add the issues found in the customer's message. Each item: {"type", "customer_text"}.

    An issue type that is already open on the case is not added twice. Returns the new issues.
    """
    current = copy.deepcopy(case.issues)
    open_types = {i["type"] for i in current if i["status"] not in SETTLED_STATUSES}
    added: list[dict[str, Any]] = []
    for item in issues:
        issue = CaseIssue(
            issue_id=f"I{len(current) + 1}",
            type=item["type"],
            customer_text=item.get("customer_text"),
        ).model_dump()
        if issue["type"] in open_types:
            continue
        current.append(issue)
        open_types.add(issue["type"])
        added.append(issue)
    if added:
        _save(case, current)
        record_event(db, case.case_id, agent=agent, event_type="issues_identified",
                     payload={"issues": [{"issue_id": i["issue_id"], "type": i["type"]} for i in added]})
    return added


def get_issue(case: Case, issue_id: str) -> dict[str, Any]:
    for issue in case.issues:
        if issue["issue_id"] == issue_id:
            return issue
    raise NotFoundError(f"Issue {issue_id} not found on case {case.case_id}.")


def unsettled_issues(case: Case) -> list[dict[str, Any]]:
    """Issues without an outcome and without a named owner: the front desk is not done yet."""
    return [i for i in case.issues if i["status"] not in SETTLED_STATUSES and not i.get("owner")]


def assign_issues(
    db: Session, case: Case, issue_ids: list[str], specialist: str, *, agent: str = "front_desk"
) -> HandoffPacket:
    """Hand issues to the specialist that owns them, and return the handoff packet it receives."""
    if specialist not in SPECIALISTS:
        raise BadRequestError(f"Unknown specialist: {specialist}.")
    if case.order_id is None:
        raise ConflictError("Verify the order before handing issues to a specialist.")
    current = copy.deepcopy(case.issues)
    by_id = {i["issue_id"]: i for i in current}
    for issue_id in issue_ids:
        issue = by_id.get(issue_id)
        if issue is None:
            raise NotFoundError(f"Issue {issue_id} not found on case {case.case_id}.")
        owner = SPECIALIST_FOR.get(issue["type"])
        if owner != specialist:
            raise BadRequestError(
                f"Issue {issue_id} ({issue['type']}) belongs to {owner or 'a person'}, not {specialist}."
            )
        if issue["status"] in SETTLED_STATUSES:
            raise ConflictError(f"Issue {issue_id} is already resolved.")
        issue["status"] = "assigned"
        issue["assigned_to"] = specialist
    _save(case, current)
    packet = build_handoff(case, issue_ids, specialist, action_status="assigned")
    record_event(db, case.case_id, agent=agent, event_type="handoff", payload=packet.model_dump())
    return packet


def hand_for_submission(
    db: Session, case: Case, issue_ids: list[str], *, agent: str = "front_desk"
) -> HandoffPacket:
    """Pass finished delivery issues to billing so it can submit them in the combined ticket.

    The issues keep their delivery finding and owner; billing only submits the remedy.
    """
    for issue_id in issue_ids:
        issue = get_issue(case, issue_id)
        if SPECIALIST_FOR.get(issue["type"]) != "delivery_specialist":
            raise BadRequestError(f"Issue {issue_id} ({issue['type']}) is not a delivery issue.")
        if issue["status"] != "investigated":
            raise ConflictError(
                f"Issue {issue_id} has no delivery finding yet; hand it to delivery_specialist first."
            )
    packet = build_handoff(case, issue_ids, "billing_specialist", action_status="for_refund_submission")
    record_event(db, case.case_id, agent=agent, event_type="handoff", payload=packet.model_dump())
    return packet


def build_handoff(
    case: Case, issue_ids: list[str], next_owner: str, *, action_status: str
) -> HandoffPacket:
    """The packet that travels with a handoff: case, verified customer and order, issues, evidence."""
    issues = [CaseIssue(**get_issue(case, i)) for i in issue_ids]
    return HandoffPacket(
        case_id=case.case_id,
        customer_id=case.customer_id,
        order_id=case.order_id,
        issues=issues,
        evidence_refs=sorted({ref for i in issues for ref in i.evidence_refs}),
        findings=[
            {"issue_id": i.issue_id, **i.finding} for i in issues if i.finding is not None
        ],
        action_status=action_status,
        next_owner=next_owner,
    )


def record_quality_report(
    db: Session, case: Case, issue_id: str, report_text: str, *, agent: str = "delivery_specialist"
) -> dict[str, Any]:
    """Store the customer's own words about food quality on the issue (needed for R2 cold)."""
    text = report_text.strip()
    if not text:
        raise BadRequestError("The food-quality report is empty.")
    issue = _update_issue(case, issue_id, customer_report=text)
    record_event(db, case.case_id, agent=agent, event_type="quality_report",
                 payload={"issue_id": issue_id, "report": text})
    return issue


def find_order_quality_report(
    db: Session, *, customer_id: int, order_id: int, exclude_case_id: int
) -> dict[str, Any] | None:
    """A cold-food report this customer already made about this order on an earlier case."""
    stmt = (
        select(Case)
        .where(Case.customer_id == customer_id, Case.order_id == order_id, Case.case_id != exclude_case_id)
        .order_by(Case.case_id)
    )
    for earlier in db.scalars(stmt).all():
        for issue in earlier.issues:
            if issue["type"] == "cold_food" and issue.get("customer_report"):
                return {"case_id": earlier.case_id, "issue_id": issue["issue_id"],
                        "report": issue["customer_report"]}
    return None


def reuse_quality_report(
    db: Session, case: Case, issue_id: str, existing: dict[str, Any], *, agent: str = "delivery_specialist"
) -> dict[str, Any]:
    """Link an issue to a report already on record instead of recording a second one."""
    source = f"case:{existing['case_id']}/{existing['issue_id']}"
    issue = _update_issue(case, issue_id, customer_report=existing["report"])
    record_event(db, case.case_id, agent=agent, event_type="quality_report_reused",
                 payload={"issue_id": issue_id, "report": existing["report"], "reused_from": source})
    return issue


def record_finding(
    db: Session,
    case: Case,
    issue_id: str,
    *,
    agent: str,
    finding: dict[str, Any],
    evidence_refs: list[str],
    recommendation: str | None = None,
) -> dict[str, Any]:
    """A specialist's verified finding for one issue, with the records it rests on."""
    issue = get_issue(case, issue_id)
    if issue.get("assigned_to") != agent:
        raise ConflictError(f"Issue {issue_id} is assigned to {issue.get('assigned_to')}, not {agent}.")
    issue = _update_issue(
        case, issue_id,
        status="investigated",
        finding=finding,
        evidence_refs=sorted(set(evidence_refs)),
        recommendation=recommendation,
    )
    record_event(db, case.case_id, agent=agent, event_type="finding",
                 payload={"issue_id": issue_id, "finding": finding,
                          "evidence_refs": issue["evidence_refs"], "recommendation": recommendation})
    return issue


def resolve_issue(
    db: Session, case: Case, issue_id: str, *, outcome: str, agent: str
) -> dict[str, Any]:
    issue = _update_issue(case, issue_id, status="resolved", outcome=outcome)
    record_event(db, case.case_id, agent=agent, event_type="issue_resolved",
                 payload={"issue_id": issue_id, "outcome": outcome})
    return issue


def hand_to_human(
    db: Session, case: Case, issue_id: str, *, reason: str, agent: str = "front_desk"
) -> dict[str, Any]:
    """Open a human handoff: the issue waits for the reviewer, with the reason recorded."""
    issue = _update_issue(case, issue_id, status="needs_human", assigned_to="human_reviewer",
                          outcome=reason)
    packet = build_handoff(case, [issue_id], "human_reviewer", action_status="needs_human")
    record_event(db, case.case_id, agent=agent, event_type="needs_human",
                 payload={"reason": reason, **packet.model_dump()})
    return issue


def take_ownership(db: Session, case: Case, issue_id: str, *, owner: str) -> dict[str, Any]:
    """A named person takes an unresolved issue. owner comes from the reviewer's identity."""
    issue = get_issue(case, issue_id)
    if issue["status"] in SETTLED_STATUSES:
        raise ConflictError(f"Issue {issue_id} is already resolved.")
    issue = _update_issue(case, issue_id, owner=owner, assigned_to="human_reviewer",
                          status="needs_human")
    record_event(db, case.case_id, agent="human_reviewer", event_type="ownership_taken",
                 payload={"issue_id": issue_id, "owner": owner})
    return issue


def request_clarification(
    db: Session, case: Case, issue_ids: list[str], question: str, *, agent: str = "front_desk"
) -> None:
    """The front desk needs more information from the customer before it can continue."""
    for issue_id in issue_ids:
        _update_issue(case, issue_id, status="waiting_customer")
    record_event(db, case.case_id, agent=agent, event_type="clarification_requested",
                 payload={"issue_ids": issue_ids, "question": question})


# --------------------------------------------------------------------------------------
# Refunds on a case
# --------------------------------------------------------------------------------------
def record_refund_result(
    db: Session, case: Case, issue_ids: list[str], result: dict[str, Any],
    *, agent: str = "billing_specialist",
) -> None:
    """Record what the refund workflow returned for the issues it covered."""
    record_event(db, case.case_id, agent="refund_workflow", event_type="refund_result",
                 payload={"issue_ids": issue_ids, "submitted_by": agent, **result})
    status = result.get("status")
    for issue_id in issue_ids:
        if status in {"issued", "already_issued"}:
            refs = ", ".join(r["txn_ref"] for r in result.get("refunds", []))
            outcome = (f"refunded ({refs})" if status == "issued"
                       else f"already refunded on an earlier ticket ({refs})")
            _update_issue(case, issue_id, status="resolved", outcome=outcome)
        elif status in {"pending_approval", "pending_review", "needs_human"}:
            _update_issue(case, issue_id, status="needs_human", assigned_to="human_reviewer",
                          outcome=f"refund {status}")
        elif status == "no_eligible_refund":
            _update_issue(case, issue_id, status="resolved", outcome="no refund owed")


def list_case_refund_requests(db: Session, case_id: int) -> list[RefundRequest]:
    stmt = (
        select(RefundRequest)
        .where(RefundRequest.case_id == case_id)
        .order_by(RefundRequest.request_id)
    )
    return list(db.scalars(stmt).all())


def list_case_refunds(db: Session, case_id: int) -> list[Refunds]:
    """Refund entries written for this case's requests: the transaction references."""
    stmt = (
        select(Refunds)
        .join(RefundRequest, Refunds.request_id == RefundRequest.request_id)
        .where(RefundRequest.case_id == case_id)
        .order_by(Refunds.refund_id)
    )
    return list(db.scalars(stmt).all())


# --------------------------------------------------------------------------------------
# History and status
# --------------------------------------------------------------------------------------
def record_event(
    db: Session, case_id: int, *, agent: str, event_type: str, payload: dict[str, Any] | None = None
) -> CaseEvent:
    event = CaseEvent(case_id=case_id, agent=agent, event_type=event_type, payload=payload or {})
    db.add(event)
    db.flush()
    return event


def record_customer_reply(db: Session, case: Case, reply: str) -> CaseEvent:
    return record_event(db, case.case_id, agent="front_desk", event_type="customer_reply",
                        payload={"reply": reply})


def list_events(db: Session, case_id: int) -> list[CaseEvent]:
    stmt = select(CaseEvent).where(CaseEvent.case_id == case_id).order_by(CaseEvent.event_id)
    return list(db.scalars(stmt).all())


def refresh_status(case: Case) -> str:
    """Derive the case status from its issues and store it."""
    statuses = [i["status"] for i in case.issues]
    if not statuses:
        status = "open"
    elif "waiting_customer" in statuses:
        status = "waiting_customer"
    elif all(s in SETTLED_STATUSES for s in statuses):
        status = "resolved"
    elif all(s in SETTLED_STATUSES or s == "needs_human" for s in statuses):
        status = "waiting_human"
    else:
        status = "in_progress"
    case.status = status
    return status


def case_record(db: Session, case: Case) -> dict[str, Any]:
    """The full case: issues, history, refund requests and the refunds actually paid."""
    return {
        "case": case,
        "events": list_events(db, case.case_id),
        "refund_requests": list_case_refund_requests(db, case.case_id),
        "refunds": list_case_refunds(db, case.case_id),
    }


# --------------------------------------------------------------------------------------
# Private helpers
# --------------------------------------------------------------------------------------
def _save(case: Case, issues: list[dict[str, Any]]) -> None:
    case.issues = issues  # a new list, so SQLAlchemy writes the JSONB column
    refresh_status(case)


def _update_issue(case: Case, issue_id: str, **changes: Any) -> dict[str, Any]:
    current = copy.deepcopy(case.issues)
    for issue in current:
        if issue["issue_id"] == issue_id:
            issue.update(changes)
            CaseIssue(**issue)  # validate: unknown status or type raises here
            _save(case, current)
            return issue
    raise NotFoundError(f"Issue {issue_id} not found on case {case.case_id}.")
