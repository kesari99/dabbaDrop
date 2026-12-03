"""Demo-only helpers for running the scenarios from the UI or Postman. No auth.

Remove this router (and its line in routes/__init__.py) before anything goes public.
"""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.controllers import dev_controller
from app.database.session import get_db
from app.schemas import FaultsState, ResetRequest, ResetResponse

router = APIRouter(prefix="/dev", tags=["dev (demo only)"])


@router.post("/reset", response_model=ResetResponse)
def reset_data(body: ResetRequest = ResetRequest(), db: Session = Depends(get_db)):
    """Wipe customers/orders/payments/refunds and reload the assignment's starter records."""
    return dev_controller.reset_data(db, body)


@router.get("/faults", response_model=FaultsState)
def get_faults():
    return dev_controller.get_faults()


@router.post("/faults", response_model=FaultsState)
def set_faults(body: FaultsState):
    return dev_controller.set_faults(body)
