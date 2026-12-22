"""Calculate the shared IST deadline classification and automatic priority."""

from dataclasses import dataclass
from datetime import date, datetime, time, timezone
from enum import StrEnum
from zoneinfo import ZoneInfo

from app.models import Task, TaskPriority, TaskStatus


IST = ZoneInfo("Asia/Kolkata")


class DeadlineStatus(StrEnum):
    DUE_TODAY = "due_today"
    UPCOMING = "upcoming"
    OVERDUE = "overdue"
    POTENTIALLY_OVERDUE = "potentially_overdue"
    NO_DEADLINE = "no_deadline"


@dataclass(frozen=True, slots=True)
class TaskTiming:
    dates: tuple[date, ...]
    status: DeadlineStatus | None
    priority: TaskPriority
    due_time: time | None = None

    @property
    def effective_date(self) -> date | None:
        return self.dates[0] if self.dates else None


def ist_now(instant: datetime | None = None) -> datetime:
    stamp = instant if instant is not None else datetime.now(timezone.utc)
    if stamp.utcoffset() is None:
        raise ValueError("IST conversion requires an explicit timezone.")
    return stamp.astimezone(IST)


def _dates(task: Task) -> tuple[date, ...]:
    dates = set()
    if isinstance(task.deadline_alternatives, list):
        for value in task.deadline_alternatives:
            if not isinstance(value, str):
                continue
            try:
                day = date.fromisoformat(value)
            except ValueError:
                continue
            if value == day.isoformat():
                dates.add(day)
    if not dates and task.due_date is not None:
        dates.add(task.due_date)
    return tuple(sorted(dates))


def classify_task(task: Task, today: date | datetime) -> TaskTiming:
    local = ist_now(today) if isinstance(today, datetime) else None
    if local is not None:
        today = local.date()
    dates = _dates(task)
    due_time = task.due_time if len(dates) == 1 and dates[0] == task.due_date else None
    priority = TaskPriority(task.priority or TaskPriority.NORMAL)
    if task.status != TaskStatus.PENDING:
        return TaskTiming(dates, None, priority, due_time)

    if not dates:
        status = DeadlineStatus.NO_DEADLINE
    elif dates[-1] < today or (
        due_time is not None and local is not None and local > datetime.combine(dates[0], due_time, IST)
    ):
        status = DeadlineStatus.OVERDUE
    elif dates[0] < today:
        status = DeadlineStatus.POTENTIALLY_OVERDUE
    elif dates[0] == today:
        status = DeadlineStatus.DUE_TODAY
    else:
        status = DeadlineStatus.UPCOMING

    if not task.priority_locked:
        if task.explicit_urgency or (dates and (dates[0] - today).days <= 1):
            priority = TaskPriority.HIGH
        elif task.explicit_non_urgency:
            priority = TaskPriority.LOW
        else:
            priority = TaskPriority.NORMAL
    return TaskTiming(dates, status, priority, due_time)


def refresh_task_priority(task: Task, today: date) -> None:
    """Persist the shared priority for active tasks only."""
    if task.status == TaskStatus.PENDING:
        task.priority = classify_task(task, today).priority
