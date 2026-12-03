from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.controllers import refund_controller
from app.database.session import get_db
from app.schemas import LedgerEntryOut, RefundDecisionRequest, RefundOutcome, RefundRequestOut

router = APIRouter(tags=["refunds"])


@router.get("/refunds", response_model=list[LedgerEntryOut])
def list_ledger(db: Session = Depends(get_db)):
    """Every refund entry. A row exists only if money moved."""
    return refund_controller.list_ledger(db)


@router.get("/refund-requests", response_model=list[RefundRequestOut])
def list_refund_requests(db: Session = Depends(get_db)):
    """Every refund request and its status, newest first."""
    return refund_controller.list_refund_requests(db)


@router.get("/refund-requests/pending", response_model=list[RefundRequestOut])
def list_pending_approvals(db: Session = Depends(get_db)):
    """Requests waiting for a person to approve or reject."""
    return refund_controller.list_pending_approvals(db)


@router.post(
    "/refund-requests/{request_id}/decision",
    response_model=RefundOutcome,
    responses={404: {"description": "No such request"}, 409: {"description": "Not pending approval"}},
)
def decide_refund_request(
    request_id: int, body: RefundDecisionRequest, db: Session = Depends(get_db)
):
    """Approve or reject a request that is pending approval."""
    return refund_controller.decide_refund_request(db, request_id, body)
