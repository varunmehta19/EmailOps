
"""ORM model for scheduled task reminders."""

from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.task import Task


class ReminderKind(StrEnum):
    """Supported task reminder categories."""

    DUE_SOON = "due_soon"
    OVERDUE = "overdue"


class Reminder(Base):
    """Store scheduled reminders and their delivery state."""

    __tablename__ = "reminders"

    __table_args__ = (
        UniqueConstraint("task_id", "kind", "remind_at"),
        UniqueConstraint("task_id", "notification_batch"),
        Index(None, "sent", "remind_at"),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    task_id: Mapped[int] = mapped_column(
        ForeignKey("tasks.id"),
        nullable=False,
        index=True,
    )

    remind_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
    )

    kind: Mapped[ReminderKind] = mapped_column(
        Enum(
            ReminderKind,
            values_callable=lambda members: [
                member.value for member in members
            ],
            validate_strings=True,
        ),
        nullable=False,
    )

    sent: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("0"),
    )

    sent_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    notification_batch: Mapped[date | None] = mapped_column(Date)
    read_at: Mapped[datetime | None] = mapped_column(DateTime)
    cleared_at: Mapped[datetime | None] = mapped_column(DateTime)

    task: Mapped[Task] = relationship(
        back_populates="reminders",
    )
