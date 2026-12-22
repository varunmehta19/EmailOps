"""Dashboard, settings, and synchronization endpoints."""

from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, StrictBool, field_validator
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.api_dependencies import ConnectedAccount, DatabaseSession, cached_address, lookup_account
from app.calendar_api import task_calendar_states
from app.models import CalendarSettings, TaskPriority, User
from app.reminder_service import reconcile_reminders
from app.sync_jobs import SyncBusy, SyncJobState
from app.extraction_retry import provider_retry_status
from app.task_api import TaskCard, task_card
from app.task_queries import TaskFilters, TaskView, load_task_view, select_tasks
from app.task_timing import DeadlineStatus, ist_now


router = APIRouter()
_ATTENTION = [DeadlineStatus.OVERDUE, DeadlineStatus.POTENTIALLY_OVERDUE, DeadlineStatus.DUE_TODAY]
SyncMinutes = Literal[5, 10, 15, 30, 60]
Appearance = Literal["light", "dark", "system"]


class DashboardSummary(BaseModel):
    pending: int
    due_today: int
    overdue: int
    potentially_overdue: int
    high_priority: int
    needs_review: int
    attention: list[TaskCard]


class AccountSettings(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    auto_sync_minutes: SyncMinutes | None
    deadline_reminders_enabled: bool
    overdue_reminders_enabled: bool
    appearance: Appearance


class SettingsChanges(BaseModel):
    model_config = ConfigDict(extra="forbid")

    auto_sync_minutes: SyncMinutes | None = None
    deadline_reminders_enabled: StrictBool | None = None
    overdue_reminders_enabled: StrictBool | None = None
    appearance: Appearance | None = None

    @field_validator("deadline_reminders_enabled", "overdue_reminders_enabled", "appearance")
    @classmethod
    def reject_explicit_null(cls, value):
        if value is None:
            raise ValueError("Supply a value or omit the setting.")
        return value


class SyncStatus(SyncJobState):
    last_synced_at: datetime | None = None
    retry_not_before: datetime | None = None
    rate_limited: bool = False
    calendar_revision: str | None = None


def _sync_status(session: DatabaseSession, address: str, job: SyncJobState, active_calendar=None) -> SyncStatus:
    account = lookup_account(session, address)
    stamp = account.last_sync_at if account else None
    retry = None
    rate_limited = False
    if account and (job.failed_stage == "extraction" or job.state == "idle"):
        retry, rate_limited = provider_retry_status(session, account.id, datetime.now(timezone.utc))
    try:
        calendar = session.get(CalendarSettings, account.id) if account else None
    except SQLAlchemyError:
        calendar = None
    revision = None
    if calendar is not None:
        running = isinstance(active_calendar, tuple) and active_calendar[0] == account.id
        revision = repr((calendar.enabled, calendar.change_version, calendar.connection, calendar.last_synced_at, running))
    return SyncStatus(
        **job.model_dump(), last_synced_at=stamp.replace(tzinfo=timezone.utc) if stamp else None,
        retry_not_before=retry,
        rate_limited=rate_limited, calendar_revision=revision,
    )


@router.get("/dashboard")
def dashboard(request: Request, account: ConnectedAccount, session: DatabaseSession) -> DashboardSummary:
    instant = ist_now(request.app.state.clock())
    pending = load_task_view(session, account.id, TaskView.PENDING)
    items = select_tasks(pending, TaskFilters(), instant)
    review = load_task_view(session, account.id, TaskView.REVIEW)
    attention = [(task, timing) for task, timing in items
                 if timing.status in _ATTENTION or timing.priority == TaskPriority.HIGH]
    cards = [task_card(task, timing) for task, timing in attention]
    states = task_calendar_states(session, account, attention, instant.date(), request.app.state.calendar_worker.active_task)
    for card in cards:
        card.calendar_state = states.get(card.id)
    return DashboardSummary(
        pending=len(pending),
        due_today=sum(timing.status == DeadlineStatus.DUE_TODAY for _, timing in items),
        overdue=sum(timing.status == DeadlineStatus.OVERDUE for _, timing in items),
        potentially_overdue=sum(timing.status == DeadlineStatus.POTENTIALLY_OVERDUE for _, timing in items),
        high_priority=sum(timing.priority == TaskPriority.HIGH for _, timing in items),
        needs_review=len(review),
        attention=cards,
    )


@router.get("/settings")
def settings(account: ConnectedAccount) -> AccountSettings:
    return AccountSettings.model_validate(account)


@router.patch("/settings")
def change_settings(
    changes: SettingsChanges, request: Request, account: ConnectedAccount, session: DatabaseSession,
) -> AccountSettings:
    current = session.scalar(select(User).where(User.id == account.id)
                             .with_for_update().execution_options(populate_existing=True))
    if current is None:
        raise HTTPException(409, "The connected account is unavailable.")
    updates = changes.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(current, field, value)
    if {"deadline_reminders_enabled", "overdue_reminders_enabled"} & updates.keys():
        reconcile_reminders(session, account.id, request.app.state.clock())
    result = AccountSettings.model_validate(current)
    session.commit()
    return result


@router.get("/sync")
def sync_status(request: Request, session: DatabaseSession) -> SyncStatus:
    address = cached_address(request)
    return _sync_status(session, address, request.app.state.sync_jobs.snapshot(address),
                        request.app.state.calendar_worker.active_task)


@router.post("/sync", status_code=202)
def start_sync(request: Request, session: DatabaseSession) -> SyncStatus:
    address = cached_address(request)
    try:
        job = request.app.state.sync_jobs.start(address)
    except SyncBusy as error:
        raise HTTPException(409, str(error)) from None
    return _sync_status(session, address, job)
