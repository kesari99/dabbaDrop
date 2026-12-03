from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models import Order, Payment
from app.services import order_service, payment_service


def get_order(db: Session, order_id: int) -> Order:
    order = order_service.get_order(db, order_id)
    if order is None:
        raise NotFoundError("Order not found")
    return order


def list_order_payments(db: Session, order_id: int) -> list[Payment]:
    get_order(db, order_id)  # 404 if the order doesn't exist
    return payment_service.list_order_payments(db, order_id)
