from typing import Any

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.models.mixin import TimestampMixin


class RefundRequest(TimestampMixin, Base):
    __tablename__ = "refund_requests"

    request_id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    request_key: Mapped[str] = mapped_column(
        String(64),
        unique=True,
        nullable=False,
    )

    customer_id: Mapped[int] = mapped_column(
        ForeignKey("customers.customer_id"),
        nullable=False,
        index=True,
    )

    order_id: Mapped[int] = mapped_column(
        ForeignKey("orders.order_id"), nullable=False, index=True
    )

    # The support case this refund belongs to (null for requests made before Phase 3).
    case_id: Mapped[int | None] = mapped_column(
        ForeignKey("cases.case_id"),
        nullable=True,
        index=True,
    )

    lines: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=False,
    )

    total_inr: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    status: Mapped[str] = mapped_column(String(20), nullable=False)
    decided_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
