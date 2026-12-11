"""ORM model for Outlook email messages."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    JSON,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.mysql import MEDIUMTEXT
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.processing_log import ProcessingLog
    from app.models.task import Task
    from app.models.user import User


class EmailStatus(StrEnum):
    """Supported email processing statuses."""

    PENDING = "pending"
    PROCESSED = "processed"
    SKIPPED = "skipped"
    FAILED = "failed"


class Email(Base):
    """Store Outlook messages and their processing state."""

    __tablename__ = "emails"

    __table_args__ = (
        UniqueConstraint("user_id", "graph_message_id"),
        UniqueConstraint("id", "user_id"),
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

    graph_message_id: Mapped[str] = mapped_column(
        String(255, collation="utf8mb4_bin"),
        nullable=False,
    )

    internet_message_id: Mapped[str | None] = mapped_column(
        String(998),
        nullable=True,
    )

    conversation_id: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    graph_message_type: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    subject: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    sender_name: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    sender_email: Mapped[str | None] = mapped_column(
        String(320),
        nullable=True,
    )

    to_emails: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    cc_emails: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    filter_headers: Mapped[dict | None] = mapped_column(
        JSON(none_as_null=True),
        nullable=True,
    )

    has_attachments: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
    )

    received_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
    )

    body_raw: Mapped[str | None] = mapped_column(
        MEDIUMTEXT,
        nullable=True,
    )

    body_content_type: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True,
    )

    body_clean: Mapped[str | None] = mapped_column(
        MEDIUMTEXT,
        nullable=True,
    )

    classification_flags: Mapped[list[str] | None] = mapped_column(
        JSON(none_as_null=True),
        nullable=True,
    )

    web_link: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    status: Mapped[EmailStatus] = mapped_column(
        Enum(
            EmailStatus,
            values_callable=lambda members: [
                member.value for member in members
            ],
            validate_strings=True,
        ),
        nullable=False,
        server_default=EmailStatus.PENDING.value,
    )

    skip_reason: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )

    user: Mapped[User] = relationship(
        back_populates="emails",
    )

    tasks: Mapped[list[Task]] = relationship(
        primaryjoin=(
            "and_(Email.id == foreign(Task.email_id), "
            "Email.user_id == Task.user_id)"
        ),
        back_populates="email",
    )

    processing_logs: Mapped[list[ProcessingLog]] = relationship(
        back_populates="email",
    )