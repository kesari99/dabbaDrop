from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.controllers import customer_controller
from app.database.session import get_db
from app.schemas import CustomerOut, OrderOut

router = APIRouter(prefix="/customers", tags=["customers"])


@router.get("", response_model=list[CustomerOut])
def list_customers(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    return customer_controller.list_customers(db, limit=limit, offset=offset)


@router.get("/{customer_id}", response_model=CustomerOut)
def get_customer(customer_id: int, db: Session = Depends(get_db)):
    return customer_controller.get_customer(db, customer_id)


@router.get("/{customer_id}/orders", response_model=list[OrderOut])
def list_customer_orders(customer_id: int, db: Session = Depends(get_db)):
    return customer_controller.list_customer_orders(db, customer_id)
