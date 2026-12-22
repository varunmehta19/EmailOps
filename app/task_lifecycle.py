"""Apply account-scoped lifecycle actions and edits to personal tasks."""

from datetime import date, datetime, time, timezone
from enum import StrEnum
import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.calendar_wake import wake_calendar
from app.extraction_schemas import DatabaseText
from app.models import Task, TaskPriority, TaskStatus, User
from app.task_timing import ist_now, refresh_task_priority


class TaskNotFound(LookupError):
    """The connected account has no task at this ID."""


class InvalidTaskTransition(ValueError):
    """The requested change is unavailable in this task's current state."""


class TaskAction(StrEnum):
    CONFIRM = "confirm"
    REVIEW = "review"
    DONE = "done"
    DISCARD = "discard"
    REOPEN = "reopen"
    RESTORE = "restore"


class TaskEdits(BaseModel):
    """Explicit changes to the user-editable fields of an open task."""

    model_config = ConfigDict(extra="forbid")

    title: DatabaseText | None = None
    notes: Annotated[str, StringConstraints(strip_whitespace=True, max_length=10000)] | None = None
    deadlines: list[date] | None = None
    due_time: time | None = None
    priority: Literal["automatic", "high", "normal", "low"] | None = None

    @field_validator("due_time", mode="before")
    @classmethod
    def require_ist_clock_time(cls, value):
        if value is None:
            return None
        if isinstance(value, str) and re.fullmatch(r"\d{2}:\d{2}(?::\d{2})?", value):
            return time.fromisoformat(value)
        if isinstance(value, time) and value.tzinfo is None and not value.microsecond:
            return value
        raise ValueError("Use an IST time in HH:MM or HH:MM:SS format.")

    @field_validator("title", "priority")
    @classmethod
    def require_value_when_supplied(cls, value):
        if value is None:
            raise ValueError("Supply a value or omit the field.")
        return value

    @field_validator("deadlines", mode="before")
    @classmethod
    def require_calendar_dates(cls, value):
        if value is None:
            return None
        if not isinstance(value, list):
            raise ValueError("Use a list of ISO calendar dates.")
        days = set()
        for entry in value:
            if type(entry) is date:
                days.add(entry)
                continue
            if not isinstance(entry, str) or len(entry) != 10:
                raise ValueError("Use YYYY-MM-DD for each calendar date.")
            day = date.fromisoformat(entry)
            if day.isoformat() != entry:
                raise ValueError("Use YYYY-MM-DD for each calendar date.")
            days.add(day)
        return sorted(days)


def lock_task(session: Session, account_id: int, task_id: int) -> Task:
    task = session.scalar(
        select(Task).where(Task.user_id == account_id, Task.id == task_id).with_for_update()
    )
    if task is None:
        raise TaskNotFound("Task is unavailable.")
    return task


_TRANSITIONS = {
    TaskAction.DONE: (TaskStatus.PENDING, TaskStatus.DONE),
    TaskAction.DISCARD: (TaskStatus.PENDING, TaskStatus.DISMISSED),
    TaskAction.REOPEN: (TaskStatus.DONE, TaskStatus.PENDING),
    TaskAction.RESTORE: (TaskStatus.DISMISSED, TaskStatus.PENDING),
}


def apply_task_action(
    session: Session, account_id: int, task_id: int, action: TaskAction,
    *, now: datetime | None = None,
) -> Task:
    task = lock_task(session, account_id, task_id)
    if action == TaskAction.REVIEW:
        if task.status != TaskStatus.PENDING:
            raise InvalidTaskTransition("Only an open task can be moved to review.")
        if not task.needs_review:
            task.needs_review = True
            task.review_reasons = ["You marked this task for review."]
            if task.due_date is not None:
                wake_calendar(session, account_id)
        return task
    if action == TaskAction.CONFIRM:
        if task.status != TaskStatus.PENDING:
            raise InvalidTaskTransition("Only an open task can be confirmed.")
        if task.needs_review:
            today = ist_now(now).date()
            user = session.get(User, account_id)
            task.owner = user.ms_email
            task.needs_review = False
            refresh_task_priority(task, today)
            if task.due_date is not None:
                wake_calendar(session, account_id)
        return task

    previous, target = _TRANSITIONS[action]
    if task.status == target:
        return task
    if task.status != previous or (action == TaskAction.DONE and task.needs_review):
        raise InvalidTaskTransition("This action is unavailable for the task.")
    instant = now if now is not None else datetime.now(timezone.utc)
    today = ist_now(instant).date()
    if previous == TaskStatus.PENDING:
        refresh_task_priority(task, today)
    task.status = target
    task.completed_at = (
        instant.astimezone(timezone.utc).replace(tzinfo=None) if action == TaskAction.DONE else None
    )
    if target == TaskStatus.PENDING:
        refresh_task_priority(task, today)
    if task.due_date is not None and not task.needs_review:
        wake_calendar(session, account_id)
    return task


def edit_task(
    session: Session, account_id: int, task_id: int, edits: TaskEdits, *, now: datetime | None = None,
) -> Task:
    task = lock_task(session, account_id, task_id)
    if task.status != TaskStatus.PENDING:
        raise InvalidTaskTransition("Only open tasks can be edited.")
    today = ist_now(now).date()
    fields = edits.model_fields_set
    had_date = task.due_date is not None
    if edits.due_time is not None:
        one_date = (len(edits.deadlines or ()) == 1 if "deadlines" in fields
                    else had_date and not task.deadline_alternatives and not task.deadline_unclear)
        if not one_date:
            raise InvalidTaskTransition("A deadline time requires one confirmed date.")
    if "title" in fields:
        task.title = edits.title
    if "notes" in fields:
        task.notes = edits.notes or None
    if "deadlines" in fields:
        days = edits.deadlines or []
        task.due_date = days[0] if days else None
        task.deadline_alternatives = [day.isoformat() for day in days] if len(days) > 1 else None
        task.deadline_unclear = False
        task.due_date_locked = True
        if len(days) != 1:
            task.due_time = None
    if "due_time" in fields:
        task.due_time = edits.due_time
        task.due_date_locked = True
    if "priority" in fields:
        task.priority_locked = edits.priority != "automatic"
        if task.priority_locked:
            task.priority = TaskPriority(edits.priority)
    refresh_task_priority(task, today)
    if fields and not task.needs_review and (had_date or task.due_date is not None):
        wake_calendar(session, account_id)
    return task
