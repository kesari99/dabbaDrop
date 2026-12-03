



from app.models.mixin import TimestampMixin
from app.database.base import Base
from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

class Refunds(TimestampMixin, Base):
    __tablename__ = "refunds"

    refund_id : Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    request_id : Mapped[int | None] = mapped_column(
        ForeignKey("refund_requests.request_id"),
        nullable=True,
        index=True

    )

    customer_id: Mapped[int] = mapped_column(
        ForeignKey("customers.customer_id"),
        nullable=False,
        index=True,
    )

    order_id: Mapped[int] = mapped_column(
        ForeignKey("orders.order_id"),
        nullable=False,
        index=True,
    )

    # R1 references the duplicated payment.
    # R2 does not require a payment reference.
    payment_id: Mapped[int | None] = mapped_column(
        ForeignKey("payments.payment_id"),
        nullable=True,
        index=True,
    )
    rule : Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    amount_inr : Mapped[int] = mapped_column(
        Integer,
        nullable=False,

    )

    txn_reference : Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        unique=True
    )

    idem_key : Mapped[str] = mapped_column(
        String(80),
        nullable=False,
        unique=True
    )




