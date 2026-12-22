"""Local dashboard calendar preferences, consent and task status."""

from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, StrictBool
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.api_dependencies import ConnectedAccount, DatabaseSession
from app.calendar_events import appointment_for
from app.calendar_sync import settings_for
from app.local_account import SignInState
from app.models import CalendarEvent, CalendarSettings


router = APIRouter(prefix="/calendar")
TaskCalendarState = Literal["synced", "syncing", "pending", "unsuccessful"]


class CalendarStatus(BaseModel):
    enabled: bool = False
    connection: Literal["connected", "authorization_required", "unavailable"] = "authorization_required"
    cleanup: Literal["none", "pending", "incomplete"] = "none"
    last_synced_at: datetime | None = None


class CalendarPreference(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: StrictBool
    confirm_removal: StrictBool = False


def task_calendar_states(session, account, items, today, active_task=None) -> dict[int, TaskCalendarState]:
    if not items:
        return {}
    try:
        settings = session.get(CalendarSettings, account.id)
        if settings is None or not settings.enabled:
            return {}
        desired = {
            task.id: appointment for task, timing in items
            if (appointment := appointment_for(task, account, today, timing=timing)) is not None
        }
        if not desired:
            return {}
        events = {row.task_id: row for row in session.scalars(select(CalendarEvent).where(
            CalendarEvent.user_id == account.id, CalendarEvent.task_id.in_(desired),
        ))}
    except SQLAlchemyError:
        # Missing or unavailable calendar storage must not take down the task views.
        return {}
    result = {}
    for task_id, appointment in desired.items():
        row = events.get(task_id)
        if active_task == (account.id, task_id) and (not row or row.applied != appointment.fingerprint):
            result[task_id] = "syncing"
        elif row and row.failed:
            result[task_id] = "unsuccessful"
        elif row and row.event_id and row.applied == appointment.fingerprint:
            result[task_id] = "synced"
        elif settings.connection != "connected":
            result[task_id] = "unsuccessful"
        else:
            result[task_id] = "pending"
    return result


@router.get("", response_model_exclude_none=True)
def get_calendar(account: ConnectedAccount, session: DatabaseSession) -> CalendarStatus:
    row = session.get(CalendarSettings, account.id)
    if row is None:
        return CalendarStatus()
    stamp = row.last_synced_at
    result = CalendarStatus(enabled=row.enabled is True, connection=row.connection,
                            last_synced_at=stamp.replace(tzinfo=timezone.utc) if stamp else None)
    if row.enabled is False:
        tracked = session.execute(select(CalendarEvent.failed).where(CalendarEvent.user_id == account.id)
                                  .order_by(CalendarEvent.failed.desc()).limit(1)).first()
        if tracked is not None:
            result.cleanup = "incomplete" if tracked[0] or row.connection != "connected" else "pending"
    return result


@router.patch("", response_model_exclude_none=True)
def change_calendar(preference: CalendarPreference, account: ConnectedAccount, session: DatabaseSession) -> CalendarStatus:
    if not preference.enabled and not preference.confirm_removal:
        raise HTTPException(409, "Confirm removal of EmailOps calendar events.")
    row = settings_for(session, account.id, lock=True)
    if row.enabled != preference.enabled:
        row.change_version += 1
    row.enabled = preference.enabled
    session.commit()
    return get_calendar(account, session)


@router.post("/authorize", status_code=202)
def authorize_calendar(request: Request, account: ConnectedAccount) -> SignInState:
    request.app.state.calendar_sign_in_user = account.id
    return request.app.state.calendar_sign_in.start()


@router.get("/authorize")
def calendar_authorization(request: Request, account: ConnectedAccount, session: DatabaseSession) -> SignInState:
    application = request.app.state
    if getattr(application, "calendar_sign_in_user", None) != account.id:
        return SignInState()
    state = application.calendar_sign_in.snapshot()
    if state.state == "complete":
        row = settings_for(session, account.id, lock=True)
        if row.connection == "authorization_required":
            row.retry_at = None
            row.change_version += 1
        session.commit()
        application.calendar_sign_in_user = None
    return state
