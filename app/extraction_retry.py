"""Keep provider deferrals across backend runs without repeating terminal failures."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session, aliased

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
    return provider_retry_status(session, account_id, instant)[0]


def provider_retry_status(session: Session, account_id: int, instant: datetime) -> tuple[datetime | None, bool]:
    now = _utc(instant)
    rows = session.execute(
        select(ProcessingLog.retry_not_before, ProcessingLog.created_at, ProcessingLog.error).join(Email).where(
            Email.user_id == account_id,
            ProcessingLog.status == "temporary_failure",
            or_(ProcessingLog.retry_not_before > now, ProcessingLog.created_at > now - RETRY_INTERVAL),
        )
    )
    deadlines = []
    rate_limited = False
    for retry, created, error in rows:
        deadlines.append(max(retry or created, created + RETRY_INTERVAL).replace(tzinfo=timezone.utc))
        rate_limited |= (error or "").endswith("[rate_limit, HTTP 429]")
    return max(deadlines, default=None), rate_limited


def retryable_failure(instant: datetime):
    """Select temporary failures and one delayed retry of invalid model output."""
    now = _utc(instant)
    latest = select(ProcessingLog.id).where(ProcessingLog.email_id == Email.id).order_by(
        ProcessingLog.id.desc(),
    ).limit(1).correlate(Email).scalar_subquery()
    last = aliased(ProcessingLog)
    previous_invalid = select(ProcessingLog.id).where(
        ProcessingLog.email_id == Email.id, ProcessingLog.id < last.id,
        ProcessingLog.status == "invalid_response",
    ).correlate(Email, last).exists()
    return and_(
        Email.status == EmailStatus.FAILED,
        select(last.id).where(last.id == latest, or_(
            last.status == "temporary_failure",
            and_(
                last.status == "invalid_response", ~previous_invalid,
                or_(last.error.is_(None), ~last.error.endswith("[nonretryable_response]", autoescape=True)),
                or_(last.retry_not_before <= now, and_(
                    last.retry_not_before.is_(None), last.created_at <= now - RETRY_INTERVAL,
                )),
            ),
        )).correlate(Email).exists(),
    )


def ready_retries(session: Session, account_id: int, instant: datetime) -> bool:
    if provider_on_cooldown(session, account_id, instant):
        return False
    return session.scalar(select(Email.id).where(
        Email.user_id == account_id,
        Email.classification_flags.is_not(None), Email.body_clean.is_not(None),
        Email.skip_reason.is_(None), retryable_failure(instant),
    ).limit(1)) is not None
