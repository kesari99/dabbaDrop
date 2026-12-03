"""Payment queries."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Payment


def list_order_payments(db: Session, order_id: int) -> list[Payment]:
    stmt = (
        select(Payment)
        .where(Payment.order_id == order_id)
        .order_by(Payment.payment_id)
    )
    return list(db.scalars(stmt).all())


def get_payment(db: Session, payment_id: int) -> Payment | None:
    stmt = select(Payment).where(Payment.payment_id == payment_id)
    return db.scalar(stmt)
