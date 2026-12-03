from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.models.order import Order


class Payment(Base):
    """Append-only ledger row: a charge, or a reversal pointing at a charge."""

    __tablename__ = "payments"

    __table_args__ = (
        CheckConstraint("kind IN ('charge', 'reversal')", name="ck_payment_kind"),
        CheckConstraint("amount_inr > 0", name="ck_payment_amount_positive"),
        CheckConstraint(
            "(kind = 'charge' AND ref_payment_id IS NULL) "
            "OR (kind = 'reversal' AND ref_payment_id IS NOT NULL)",
            name="ck_payment_ref_matches_kind",
        ),
    )

    payment_id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    order_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("orders.order_id"),
        nullable=False,
        index=True,
    )

    kind: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    # Always positive; `kind` says whether money came in or went back out.
    amount_inr: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    # For a reversal: the original charge it undoes. NULL for charges.
    ref_payment_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("payments.payment_id"),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # relations
    order: Mapped["Order"] = relationship(back_populates="payments")

    # Self-reference: a reversal -> its original charge, and back.
    original_payment: Mapped["Payment | None"] = relationship(
        back_populates="reversals",
        remote_side=[payment_id],
    )
    reversals: Mapped[list["Payment"]] = relationship(
        back_populates="original_payment",
    )
