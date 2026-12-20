"""Keep provider deferrals across backend runs without repeating terminal failures."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import Email, EmailStatus, ProcessingLog


RETRY_INTERVAL = timedelta(minutes=15)


def _utc(instant: datetime) -> datetime:
    return instant.astimezone(timezone.utc).replace(tzinfo=None)


def retry_not_before(instant: datetime, delay: float) -> datetime:
    try:
        return _utc(instant) + max(RETRY_INTERVAL, timedelta(seconds=delay))
    except OverflowError:
        return datetime.max.replace(microsecond=0)


def provider_on_cooldown(session: Session, account_id: int, instant: datetime) -> bool:
    return provider_retry_at(session, account_id, instant) is not None


def provider_retry_at(session: Session, account_id: int, instant: datetime) -> datetime | None:
    now = _utc(instant)
    rows = session.execute(
        select(ProcessingLog.retry_not_before, ProcessingLog.created_at).join(Email).where(
            Email.user_id == account_id,
            ProcessingLog.status == "temporary_failure",
            or_(ProcessingLog.retry_not_before > now, ProcessingLog.created_at > now - RETRY_INTERVAL),
        )
    )
    return max((max(retry or created, created + RETRY_INTERVAL).replace(tzinfo=timezone.utc)
                for retry, created in rows), default=None)


def ready_retries(session: Session, account_id: int, instant: datetime) -> bool:
    if provider_on_cooldown(session, account_id, instant):
        return False
    last_status = (
        select(ProcessingLog.status).where(ProcessingLog.email_id == Email.id)
        .order_by(ProcessingLog.id.desc()).limit(1).scalar_subquery()
    )
    return session.scalar(select(Email.id).where(
        Email.user_id == account_id, Email.status == EmailStatus.FAILED,
        Email.classification_flags.is_not(None), Email.body_clean.is_not(None),
        Email.skip_reason.is_(None), last_status == "temporary_failure",
    ).limit(1)) is not None
