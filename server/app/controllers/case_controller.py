from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.schemas import CaseChatRequest, CaseChatResponse, CaseOut, CaseRecordOut
from app.services import case_service
from app.services.case_chat_service import run_case_chat


async def handle_case_chat(body: CaseChatRequest) -> CaseChatResponse:
    result = await run_case_chat(
        user_message=body.message,
        customer_id=body.customer_id,
        case_id=body.case_id,
    )
    return CaseChatResponse(**result)


def get_case_record(db: Session, case_id: int, customer_id: int) -> CaseRecordOut:
    case = case_service.get_customer_case(db, customer_id, case_id)
    if case is None:
        raise NotFoundError("Case not found")  # someone else's case looks the same
    return CaseRecordOut.model_validate(case_service.case_record(db, case))


def take_ownership(db: Session, case_id: int, issue_id: str, reviewer_id: str) -> CaseOut:
    with db.begin():
        case = case_service.lock_case(db, case_id)
        if case is None:
            raise NotFoundError("Case not found")
        case_service.take_ownership(db, case, issue_id, owner=reviewer_id)
        return CaseOut.model_validate(case)
