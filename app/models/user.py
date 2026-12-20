
"""ORM model for Microsoft account users."""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.email import Email
    from app.models.task import Task


class User(Base):
    """Store user identity and Outlook synchronization state."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "auto_sync_minutes IN (5, 10, 15, 30, 60)",
            name="auto_sync_minutes",
        ),
        CheckConstraint("appearance IN ('system', 'light', 'dark')", name="appearance"),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    ms_email: Mapped[str] = mapped_column(
        String(320),
        nullable=False,
        unique=True,
    )

    display_name: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    timezone: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        server_default="Asia/Kolkata",
    )

    delta_link: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    last_sync_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    # NULL means automatic synchronization is off.
    auto_sync_minutes: Mapped[int | None] = mapped_column(
        Integer().evaluates_none(), server_default=text("5")
    )
    deadline_reminders_enabled: Mapped[bool] = mapped_column(
        Boolean, server_default=text("1")
    )
    overdue_reminders_enabled: Mapped[bool] = mapped_column(
        Boolean, server_default=text("1")
    )
    appearance: Mapped[str] = mapped_column(String(6), server_default="system")
    notification_batch: Mapped[date | None] = mapped_column(Date)

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )

    emails: Mapped[list[Email]] = relationship(
        back_populates="user",
    )

    tasks: Mapped[list[Task]] = relationship(
        back_populates="user",
    )
