from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models import Payment
from app.services import payment_service


def get_payment(db: Session, payment_id: int) -> Payment:
    payment = payment_service.get_payment(db, payment_id)
    if payment is None:
        raise NotFoundError("Payment not found")
    return payment
