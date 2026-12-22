"""Calendar preferences and reconciliation state owned by EmailOps."""

from datetime import datetime
from uuid import uuid4

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class CalendarSettings(Base):
    __tablename__ = "calendar_settings"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    namespace: Mapped[str] = mapped_column(String(32), default=lambda: uuid4().hex, unique=True)
    # NULL allows successful consent to enable sync for a first-time account.
    enabled: Mapped[bool | None] = mapped_column(Boolean)
    connection: Mapped[str] = mapped_column(String(24), server_default="authorization_required")
    failures: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    retry_at: Mapped[datetime | None] = mapped_column(DateTime)
    change_version: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime)


class CalendarEvent(Base):
    __tablename__ = "calendar_events"

    user_id: Mapped[int] = mapped_column(ForeignKey("calendar_settings.user_id"), primary_key=True)
    # A task or its source may be permanently removed before Graph is reachable.
    task_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    transaction_id: Mapped[str] = mapped_column(String(36), default=lambda: str(uuid4()), unique=True)
    event_id: Mapped[str | None] = mapped_column(String(1024, collation="utf8mb4_bin"))
    create_attempted_at: Mapped[datetime | None] = mapped_column(DateTime)
    absence_observed_at: Mapped[datetime | None] = mapped_column(DateTime)
    applied: Mapped[str | None] = mapped_column(String(64))
    failed: Mapped[bool] = mapped_column(Boolean, server_default=text("0"))
    retry_at: Mapped[datetime | None] = mapped_column(DateTime)
