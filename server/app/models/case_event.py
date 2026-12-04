from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.models.case import Case


class CaseEvent(Base):
    """Append-only history of a case: handoffs, findings, refund results, replies.

    Never update or delete rows; add a new event instead. No updated_at for that reason.
    """

    __tablename__ = "case_events"

    event_id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    case_id: Mapped[int] = mapped_column(
        ForeignKey("cases.case_id"),
        nullable=False,
        index=True,
    )

    # Who acted: front_desk, delivery_specialist, billing_specialist, refund_workflow,
    # human_reviewer or system.
    agent: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    # What happened: case_created, issues_identified, handoff, finding, quality_report,
    # refund_result, needs_human, ownership_taken, issue_resolved, customer_reply, ...
    event_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
    )

    payload: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # relations
    case: Mapped["Case"] = relationship(back_populates="events")
