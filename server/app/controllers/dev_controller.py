from sqlalchemy.orm import Session

from app.schemas import FaultsState, ResetRequest, ResetResponse
from app.services import dev_service


def reset_data(db: Session, body: ResetRequest) -> ResetResponse:
    return ResetResponse.model_validate(dev_service.reset_data(db, body.variant))


def get_faults() -> FaultsState:
    return FaultsState.model_validate(dev_service.get_faults())


def set_faults(body: FaultsState) -> FaultsState:
    return FaultsState.model_validate(dev_service.set_faults(body.payment_lookup_unavailable))
