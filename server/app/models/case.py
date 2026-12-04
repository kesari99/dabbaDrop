from typing import TYPE_CHECKING, Any

from sqlalchemy import CheckConstraint, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.mixin import TimestampMixin

if TYPE_CHECKING:
    from app.models.case_event import CaseEvent


class Case(TimestampMixin, Base):
    """One customer support ticket. The front desk tracks every issue in it to an outcome or owner.

    `issues` is a list of dicts, one per problem found in the customer's message, e.g.
    {"issue_id": "I1", "type": "duplicate_charge", "status": "resolved",
     "assigned_to": "billing_specialist", "owner": None, "customer_text": "...",
     "finding": {...}, "evidence_refs": ["payment:2"], "outcome": "..."}.
    Always assign a new list to change it (in-place edits to JSONB are not tracked).
    """

    __tablename__ = "cases"
    __table_args__ = (
        CheckConstraint(
            "status IN ('open', 'in_progress', 'waiting_customer', 'waiting_human', 'resolved')",
            name="ck_case_status",
        ),
    )

    case_id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    customer_id: Mapped[int] = mapped_column(
        ForeignKey("customers.customer_id"),
        nullable=False,
        index=True,
    )

    # Set once the order is verified as belonging to the customer.
    order_id: Mapped[int | None] = mapped_column(
        ForeignKey("orders.order_id"),
        nullable=True,
        index=True,
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="open",
    )

    issues: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
    )

    # relations
    events: Mapped[list["CaseEvent"]] = relationship(
        back_populates="case",
        order_by="CaseEvent.event_id",
    )
