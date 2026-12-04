from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.controllers import case_controller
from app.core.security import require_reviewer
from app.database.session import get_db
from app.schemas import CaseChatRequest, CaseChatResponse, CaseOut, CaseRecordOut

router = APIRouter(prefix="/cases", tags=["cases (Phase 3)"])


@router.post("/chat", response_model=CaseChatResponse)
async def case_chat(body: CaseChatRequest):
    """One customer message to the front desk. Omit case_id to open a new case."""
    return await case_controller.handle_case_chat(body)


@router.get("/{case_id}", response_model=CaseRecordOut)
def get_case(case_id: int, customer_id: int = Query(...), db: Session = Depends(get_db)):
    """The full case record: issues, handoffs and history, refund requests and refunds."""
    return case_controller.get_case_record(db, case_id, customer_id)


@router.post(
    "/{case_id}/issues/{issue_id}/ownership",
    response_model=CaseOut,
    responses={401: {"description": "Missing or wrong reviewer token"}},
)
def take_ownership(
    case_id: int,
    issue_id: str,
    db: Session = Depends(get_db),
    reviewer_id: str = Depends(require_reviewer),
):
    """The human reviewer takes ownership of an unresolved issue. Reviewer only."""
    return case_controller.take_ownership(db, case_id, issue_id, reviewer_id)
