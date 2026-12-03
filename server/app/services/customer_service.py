"""Customer queries."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Customer, Order


def list_customers(db: Session, limit: int = 50, offset: int = 0) -> list[Customer]:
    stmt = (
        select(Customer)
        .order_by(Customer.customer_id)
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(stmt).all())


def get_customer(db: Session, customer_id: int) -> Customer | None:
    stmt = select(Customer).where(Customer.customer_id == customer_id)
    return db.scalar(stmt)


def lock_customer(db: Session, customer_id: int) -> Customer | None:
    """SELECT ... FOR UPDATE on one customer, so their refunds are processed one at a time."""
    stmt = select(Customer).where(Customer.customer_id == customer_id).with_for_update()
    return db.scalar(stmt)


def list_customer_orders(db: Session, customer_id: int) -> list[Order]:
    stmt = (
        select(Order)
        .where(Order.customer_id == customer_id)
        .order_by(Order.order_id)
    )
    return list(db.scalars(stmt).all())
