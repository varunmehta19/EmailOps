"""Expose the active account's current in-app notification batch."""

from datetime import date, datetime, time, timezone
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Request
from pydantic import BaseModel, ConfigDict

from app.api_dependencies import ConnectedAccount, DatabaseSession
from app.real_email_gate import contains_application_secret
from app.reminder_service import ActiveReminder, range_start, reconcile_reminders
from app.task_timing import classify_task, ist_now


router = APIRouter(prefix="/notifications")
NotificationId = Annotated[int, Path(gt=0)]


class BatchTarget(BaseModel):
    model_config = ConfigDict(extra="forbid")
    batch: date


class NotificationItem(BaseModel):
    id: int
    task_id: int
    task_title: str
    label: str
    deadline: date | None
    due_time: time | None = None
    remind_at: datetime
    read: bool


class Notifications(BaseModel):
    batch: date
    unread: int
    items: list[NotificationItem]


def _view(batch: date, active: list[ActiveReminder], instant: datetime) -> Notifications:
    today = ist_now(instant).date()
    items = [
        NotificationItem(
            id=item.reminder.id,
            task_id=item.task.id,
            task_title="Task" if contains_application_secret(item.task.title) else item.task.title,
            label=item.label,
            deadline=(range_start(item.task) if item.label == "Range Starts Tomorrow"
                      else classify_task(item.task, today).effective_date),
            due_time=item.task.due_time if item.label != "Range Starts Tomorrow" else None,
            remind_at=item.reminder.remind_at.replace(tzinfo=timezone.utc),
            read=item.reminder.read_at is not None,
        )
        for item in active
    ]
    return Notifications(batch=batch, unread=sum(not item.read for item in items), items=items)


def _stamp(instant: datetime) -> datetime:
    return instant.astimezone(timezone.utc).replace(tzinfo=None, microsecond=0)


def _require_batch(batch: date, target: BatchTarget | None):
    if target is not None and target.batch != batch:
        raise HTTPException(409, "The notification batch changed. Refresh and try again.")


@router.get("")
def list_notifications(request: Request, account: ConnectedAccount, session: DatabaseSession) -> Notifications:
    instant = request.app.state.clock()
    batch, active = reconcile_reminders(session, account.id, instant)
    response = _view(batch, active, instant)
    session.commit()
    return response


@router.post("/{notification_id}/read")
def read_notification(
    notification_id: NotificationId, request: Request, account: ConnectedAccount, session: DatabaseSession,
) -> Notifications:
    instant = request.app.state.clock()
    batch, active = reconcile_reminders(session, account.id, instant)
    for item in active:
        if item.reminder.id == notification_id:
            if item.reminder.read_at is None:
                item.reminder.read_at = _stamp(instant)
            break
    else:
        raise HTTPException(404, "Notification is unavailable.")
    response = _view(batch, active, instant)
    session.commit()
    return response


@router.post("/read-all")
def read_all(
    request: Request, account: ConnectedAccount, session: DatabaseSession, target: BatchTarget | None = None,
) -> Notifications:
    instant = request.app.state.clock()
    batch, active = reconcile_reminders(session, account.id, instant)
    _require_batch(batch, target)
    for item in active:
        if item.reminder.read_at is None:
            item.reminder.read_at = _stamp(instant)
    response = _view(batch, active, instant)
    session.commit()
    return response


@router.post("/clear")
def clear_notifications(
    request: Request, account: ConnectedAccount, session: DatabaseSession, target: BatchTarget | None = None,
) -> Notifications:
    instant = request.app.state.clock()
    batch, active = reconcile_reminders(session, account.id, instant)
    _require_batch(batch, target)
    for item in active:
        item.reminder.cleared_at = _stamp(instant)
        item.reminder.sent = False
    session.commit()
    return Notifications(batch=batch, unread=0, items=[])
