from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models import Customer, Order
from app.services import customer_service


def list_customers(db: Session, *, limit: int, offset: int) -> list[Customer]:
    return customer_service.list_customers(db, limit=limit, offset=offset)


def get_customer(db: Session, customer_id: int) -> Customer:
    customer = customer_service.get_customer(db, customer_id)
    if customer is None:
        raise NotFoundError("Customer not found")
    return customer


def list_customer_orders(db: Session, customer_id: int) -> list[Order]:
    get_customer(db, customer_id)  # 404 if the customer doesn't exist
    return customer_service.list_customer_orders(db, customer_id)
