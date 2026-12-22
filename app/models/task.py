
"""ORM model for actionable email tasks."""

from __future__ import annotations

from datetime import date, datetime, time
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CHAR,
    JSON,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    Time,
    and_,
    text,
)
from sqlalchemy.orm import Mapped, foreign, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.email import Email
    from app.models.reminder import Reminder
    from app.models.user import User


class TaskPriority(StrEnum):
    """Supported task priority levels."""

    HIGH = "high"
    NORMAL = "normal"
    LOW = "low"


class TaskStatus(StrEnum):
    """Supported task lifecycle statuses."""

    PENDING = "pending"
    DONE = "done"
    DISMISSED = "dismissed"


class TaskSource(StrEnum):
    """Supported task creation sources."""

    LLM = "llm"
    MANUAL = "manual"


class Task(Base):
    """Store actionable tasks extracted from emails."""

    __tablename__ = "tasks"

    __table_args__ = (
        ForeignKeyConstraint(
            ["email_id", "user_id"],
            ["emails.id", "emails.user_id"],
        ),
        Index(None, "user_id", "status", "due_date"),
        Index(None, "email_id", "user_id"),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"),
        nullable=False,
    )

    email_id: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    title: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    owner: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    due_date: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
    )
    due_time: Mapped[time | None] = mapped_column(Time)

    notes: Mapped[str | None] = mapped_column(Text)
    deadline_alternatives: Mapped[list[str] | None] = mapped_column(
        JSON(none_as_null=True)
    )
    deadline_unclear: Mapped[bool] = mapped_column(Boolean, server_default=text("0"))
    due_date_locked: Mapped[bool] = mapped_column(Boolean, server_default=text("0"))
    explicit_urgency: Mapped[bool] = mapped_column(Boolean, server_default=text("0"))
    explicit_non_urgency: Mapped[bool] = mapped_column(Boolean, server_default=text("0"))
    needs_review: Mapped[bool] = mapped_column(Boolean, server_default=text("0"))
    review_reasons: Mapped[list[str] | None] = mapped_column(JSON(none_as_null=True))

    extracted_priority: Mapped[TaskPriority | None] = mapped_column(
        Enum(
            TaskPriority,
            values_callable=lambda members: [
                member.value for member in members
            ],
            validate_strings=True,
        ),
        nullable=True,
    )

    priority: Mapped[TaskPriority] = mapped_column(
        Enum(
            TaskPriority,
            values_callable=lambda members: [
                member.value for member in members
            ],
            validate_strings=True,
        ),
        nullable=False,
        server_default=TaskPriority.NORMAL.value,
    )

    priority_locked: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("0"),
    )

    status: Mapped[TaskStatus] = mapped_column(
        Enum(
            TaskStatus,
            values_callable=lambda members: [
                member.value for member in members
            ],
            validate_strings=True,
        ),
        nullable=False,
        server_default=TaskStatus.PENDING.value,
    )

    source: Mapped[TaskSource] = mapped_column(
        Enum(
            TaskSource,
            values_callable=lambda members: [
                member.value for member in members
            ],
            validate_strings=True,
        ),
        nullable=False,
    )

    calendar_event_id: Mapped[str | None] = mapped_column(
        String(255, collation="utf8mb4_bin"),
        nullable=True,
    )

    dedupe_hash: Mapped[str] = mapped_column(
        CHAR(64),
        nullable=False,
        unique=True,
    )

    llm_raw: Mapped[dict | None] = mapped_column(
        JSON(none_as_null=True),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
        onupdate=text("CURRENT_TIMESTAMP"),
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    user: Mapped[User] = relationship(
        back_populates="tasks",
    )

    email: Mapped[Email] = relationship(
        primaryjoin=(
            "and_(Email.id == foreign(Task.email_id), "
            "Email.user_id == Task.user_id)"
        ),
        back_populates="tasks",
    )

    reminders: Mapped[list[Reminder]] = relationship(
        back_populates="task",
    )
