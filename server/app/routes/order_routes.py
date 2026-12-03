from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.controllers import order_controller
from app.database.session import get_db
from app.schemas import OrderOut, PaymentOut

router = APIRouter(prefix="/orders", tags=["orders"])


@router.get("/{order_id}", response_model=OrderOut)
def get_order(order_id: int, db: Session = Depends(get_db)):
    return order_controller.get_order(db, order_id)


@router.get("/{order_id}/payments", response_model=list[PaymentOut])
def list_order_payments(order_id: int, db: Session = Depends(get_db)):
    return order_controller.list_order_payments(db, order_id)
