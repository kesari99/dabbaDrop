from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.controllers import payment_controller
from app.database.session import get_db
from app.schemas import PaymentOut

router = APIRouter(prefix="/payments", tags=["payments"])


@router.get("/{payment_id}", response_model=PaymentOut)
def get_payment(payment_id: int, db: Session = Depends(get_db)):
    return payment_controller.get_payment(db, payment_id)
