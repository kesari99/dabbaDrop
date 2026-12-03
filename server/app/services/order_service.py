"""Order queries."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Order


def get_order(db: Session, order_id: int) -> Order | None:
    stmt = select(Order).where(Order.order_id == order_id)
    return db.scalar(stmt)


def get_customer_order(db: Session, customer_id: int, order_id: int) -> Order | None:
    """The order only if it belongs to this customer. Someone else's order counts as missing."""
    stmt = select(Order).where(
        Order.order_id == order_id,
        Order.customer_id == customer_id,
    )
    return db.scalar(stmt)
