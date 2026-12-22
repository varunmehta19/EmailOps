"""Select and sort account-owned task views with a common IST date."""

from datetime import date, datetime, time
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import Task, TaskPriority, TaskStatus
from app.task_timing import DeadlineStatus, TaskTiming, classify_task


class TaskView(StrEnum):
    PENDING = "pending"
    REVIEW = "review"
    COMPLETED = "completed"
    DISCARDED = "discarded"


class TaskSort(StrEnum):
    DEADLINE = "deadline"
    PRIORITY = "priority"
    TITLE = "title"


class TaskFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    view: TaskView = TaskView.PENDING
    q: str = Field("", max_length=200)
    deadline: list[DeadlineStatus] = Field(default_factory=list)
    priority: list[TaskPriority] = Field(default_factory=list)
    sort: TaskSort = TaskSort.DEADLINE


_VIEWS = {
    TaskView.PENDING: (TaskStatus.PENDING, False),
    TaskView.REVIEW: (TaskStatus.PENDING, True),
    TaskView.COMPLETED: (TaskStatus.DONE, None),
    TaskView.DISCARDED: (TaskStatus.DISMISSED, None),
}
_PRIORITIES = {TaskPriority.HIGH: 0, TaskPriority.NORMAL: 1, TaskPriority.LOW: 2}


def load_task_view(session: Session, account_id: int, view: TaskView) -> list[Task]:
    status, review = _VIEWS[view]
    query = select(Task).where(Task.user_id == account_id, Task.status == status)
    if review is not None:
        query = query.where(Task.needs_review == review)
    return list(session.scalars(query.options(selectinload(Task.email))))


def select_tasks(
    tasks: list[Task], filters: TaskFilters, today: date | datetime,
) -> list[tuple[Task, TaskTiming]]:
    search = filters.q.strip().casefold()
    matched = []
    for task in tasks:
        if search and not any(
            search in (field or "").casefold()
            for field in (task.title, task.email.subject, task.email.sender_name)
        ):
            continue
        timing = classify_task(task, today)
        if filters.deadline and timing.status not in filters.deadline:
            continue
        if filters.priority and timing.priority not in filters.priority:
            continue
        matched.append((task, timing))

    def order(item: tuple[Task, TaskTiming]):
        task, timing = item
        title = task.title.casefold(), task.id
        priority = _PRIORITIES[timing.priority]
        deadline = timing.effective_date is None, timing.effective_date or date.max, timing.due_time or time.max
        if filters.sort == TaskSort.TITLE:
            return title
        if filters.sort == TaskSort.PRIORITY:
            return priority, deadline, title
        return deadline, priority, title

    return sorted(matched, key=order)
