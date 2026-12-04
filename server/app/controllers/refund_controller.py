from sqlalchemy.orm import Session

from app.models import RefundRequest, Refunds
from app.schemas import RefundDecisionRequest, RefundOutcome
from app.services import refund_service


def list_ledger(db: Session) -> list[Refunds]:
    return refund_service.list_ledger(db)


def list_refund_requests(db: Session) -> list[RefundRequest]:
    return refund_service.list_refund_requests(db)


def list_pending_approvals(db: Session) -> list[RefundRequest]:
    return refund_service.list_pending_approvals(db)


def decide_refund_request(
    db: Session, request_id: int, body: RefundDecisionRequest, reviewer_id: str
) -> RefundOutcome:
    # reviewer_id is the authenticated reviewer from the route's dependency, not the body.
    # The service raises NotFoundError (404) or ConflictError (409) when it can't decide.
    outcome = refund_service.decide_refund_request(
        db, request_id, body.decision, reviewer_id, body.expected_total_inr
    )
    return RefundOutcome.model_validate(outcome)
