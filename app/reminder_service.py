"""Generate in-app reminders under one locked account and IST batch."""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import Reminder, ReminderKind, Task, TaskStatus, User
from app.task_timing import DeadlineStatus, TaskTiming, classify_task, ist_now


RESET_HOUR = 9


@dataclass(frozen=True, slots=True)
class ActiveReminder:
    reminder: Reminder
    task: Task
    label: str


def reminder_batch(instant: datetime) -> date:
    local = ist_now(instant)
    return local.date() if local.time() >= time(RESET_HOUR) else local.date() - timedelta(days=1)


def range_start(task: Task) -> date | None:
    if task.due_date_locked or not task.due_date or task.deadline_alternatives:
        return None
    original = task.llm_raw or {}
    revision = (original.get("reconciliation_by_field") or {}).get("deadline")
    latest = original.get("latest_reconciliation") or {}
    if revision is None and latest.get("field") == "deadline":
        revision = latest
    value = revision.get("range_start") if revision is not None else original.get("deadline_range_start")
    try:
        start = date.fromisoformat(value)
    except (TypeError, ValueError):
        return None
    return start if start <= task.due_date else None


def _notice(timing: TaskTiming, today: date, start: date | None = None) -> tuple[ReminderKind, str] | None:
    if timing.status == DeadlineStatus.OVERDUE:
        return ReminderKind.OVERDUE, "Overdue"
    if timing.status == DeadlineStatus.POTENTIALLY_OVERDUE:
        return ReminderKind.OVERDUE, "Potentially Overdue"
    if timing.status == DeadlineStatus.DUE_TODAY:
        return ReminderKind.DUE_SOON, "Due Today"
    effective = start or timing.effective_date
    if effective and (effective - today).days == 1:
        return ReminderKind.DUE_SOON, "Range Starts Tomorrow" if start else "Due Tomorrow"
    return None


def reconcile_reminders(
    session: Session, account_id: int, instant: datetime,
) -> tuple[date, list[ActiveReminder]]:
    """Keep at most one visible reminder per eligible task in the active batch."""
    local = ist_now(instant)
    today = local.date()
    batch = reminder_batch(instant)
    stamp = instant.astimezone(timezone.utc).replace(tzinfo=None, microsecond=0)
    session.flush()
    account = session.scalar(
        select(User).where(User.id == account_id).with_for_update().execution_options(populate_existing=True)
    )
    if account is None:
        raise LookupError("Account is unavailable.")
    # A delayed job must not reopen an older batch.
    stale = account.notification_batch is not None and batch < account.notification_batch
    if stale:
        batch = account.notification_batch
        today = max(today, batch)
    else:
        if account.notification_batch != batch:
            account_tasks = select(Task.id).where(Task.user_id == account_id)
            session.execute(delete(Reminder).where(
                Reminder.task_id.in_(account_tasks), Reminder.notification_batch < batch,
            ))
        account.notification_batch = batch
    tasks = {
        task.id: task for task in session.scalars(
            select(Task).where(Task.user_id == account_id, Task.status == TaskStatus.PENDING,
                               Task.needs_review.is_(False))
            .order_by(Task.id).with_for_update().execution_options(populate_existing=True)
        )
    }
    rows = list(session.scalars(select(Reminder).where(
        Reminder.task_id.in_(select(Task.id).where(Task.user_id == account_id)),
    ).with_for_update()))
    existing = {row.task_id: row for row in rows if row.notification_batch == batch}
    occupied = {(row.task_id, row.kind, row.remind_at): row for row in rows}
    visible = []
    for task_id in tasks.keys() | existing.keys():
        task = tasks.get(task_id)
        row = existing.get(task_id)
        notice = _notice(classify_task(task, local if today == local.date() else today), today,
                         range_start(task)) if task is not None else None
        if notice is None:
            if row is not None and not stale:
                row.sent = False
            continue
        kind, label = notice
        if row is not None and row.cleared_at is not None:
            continue
        allowed = (
            account.deadline_reminders_enabled if kind == ReminderKind.DUE_SOON
            else account.overdue_reminders_enabled
        )
        if not allowed:
            if row is not None:
                row.sent = False
            continue
        if stale:
            if row is not None and row.sent:
                visible.append(ActiveReminder(row, task, label))
            continue
        if row is None or row.kind != kind:
            # Legacy reminders retain their distinct task/kind/time unique constraint.
            when = row.remind_at if row is not None else stamp
            while (collision := occupied.get((task_id, kind, when))) is not None and collision is not row:
                when += timedelta(seconds=1)
            if row is None:
                row = Reminder(task_id=task_id, notification_batch=batch, remind_at=when, kind=kind)
                session.add(row)
            else:
                row.kind, row.remind_at = kind, when
        row.sent = True
        if row.sent_at is None:
            row.sent_at = stamp
        visible.append(ActiveReminder(row, task, label))

    session.flush()
    visible.sort(key=lambda item: (item.reminder.remind_at, item.reminder.id), reverse=True)
    return batch, visible
