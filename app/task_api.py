"""Expose the account's approved task interactions through the local API."""

from datetime import date, datetime, time, timezone
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, Request
from pydantic import BaseModel
from sqlalchemy import select

from app.api_dependencies import ConnectedAccount, DatabaseSession
from app.calendar_api import TaskCalendarState, task_calendar_states
from app.models import Task, TaskPriority, TaskStatus
from app.outlook_links import safe_outlook_link
from app.real_email_gate import contains_application_secret
from app.task_lifecycle import InvalidTaskTransition, TaskAction, TaskEdits, TaskNotFound, apply_task_action, edit_task
from app.task_queries import TaskFilters, TaskView, load_task_view, select_tasks
from app.task_timing import DeadlineStatus, TaskTiming, classify_task, ist_now


router = APIRouter(prefix="/tasks")
TaskId = Annotated[int, Path(gt=0)]


def _display(value: str | None) -> str | None:
    return value if value and not contains_application_secret(value) else None


def _utc(value: datetime | None) -> datetime | None:
    return value.replace(tzinfo=timezone.utc) if value else None


class TaskCard(BaseModel):
    id: int
    title: str
    priority: TaskPriority
    priority_locked: bool
    deadlines: tuple[date, ...]
    deadline_status: DeadlineStatus | None
    deadline_unclear: bool
    status: TaskStatus
    needs_review: bool
    subject: str | None
    sender_name: str | None
    received_at: datetime
    outlook_link: str | None
    completed_at: datetime | None
    calendar_state: TaskCalendarState | None = None
    due_time: time | None = None


class TaskDetails(TaskCard):
    notes: str | None
    owner: str | None
    review_reasons: list[str]
    review_evidence: list[str]


class TaskList(BaseModel):
    items: list[TaskCard]
    total: int
    matched: int


def task_card(task: Task, timing: TaskTiming) -> TaskCard:
    sender_name = _display(task.email.sender_name)
    if sender_name and sender_name.casefold() == (task.email.sender_email or "").casefold():
        sender_name = None
    return TaskCard(
        id=task.id, title=_display(task.title) or "Task", priority=timing.priority,
        priority_locked=task.priority_locked, deadlines=timing.dates,
        deadline_status=timing.status, deadline_unclear=task.deadline_unclear, status=task.status,
        needs_review=task.needs_review, subject=_display(task.email.subject),
        sender_name=sender_name, received_at=_utc(task.email.received_at),
        outlook_link=safe_outlook_link(task.email.web_link),
        completed_at=_utc(task.completed_at) if task.status == TaskStatus.DONE else None,
        due_time=timing.due_time,
    )


def _task_details(task: Task, today: datetime) -> TaskDetails:
    reasons = []
    evidence = []
    if task.needs_review and task.status == TaskStatus.PENDING:
        reasons = [value for reason in task.review_reasons or [] if (value := _display(reason))]
        reasons = reasons or ["Confirm whether this task belongs to you."]
        original = task.llm_raw if isinstance(task.llm_raw, dict) else {}
        quotes = original.get("evidence")
        if isinstance(quotes, dict):
            for key in ("task", "owner"):
                quote = quotes.get(key)
                if isinstance(quote, str) and (value := _display(quote)):
                    evidence.append(value[:320])
    return TaskDetails(
        **task_card(task, classify_task(task, today)).model_dump(),
        notes=_display(task.notes), owner=None if task.needs_review else "You",
        review_reasons=reasons, review_evidence=evidence,
    )


@router.get("")
def list_tasks(
    request: Request, account: ConnectedAccount, session: DatabaseSession,
    filters: Annotated[TaskFilters, Query()],
) -> TaskList:
    instant = ist_now(request.app.state.clock())
    tasks = load_task_view(session, account.id, filters.view)
    selected = select_tasks(tasks, filters, instant)
    cards = [task_card(task, timing) for task, timing in selected]
    if filters.view == TaskView.PENDING:
        states = task_calendar_states(session, account, selected, instant.date(), request.app.state.calendar_worker.active_task)
        for card in cards:
            card.calendar_state = states.get(card.id)
    return TaskList(
        items=cards,
        total=len(tasks), matched=len(selected),
    )


@router.get("/{task_id}")
def task_detail(
    task_id: TaskId, request: Request, account: ConnectedAccount, session: DatabaseSession,
) -> TaskDetails:
    task = session.scalar(select(Task).where(Task.id == task_id, Task.user_id == account.id))
    if task is None:
        raise HTTPException(404, "Task is unavailable.")
    return _task_details(task, ist_now(request.app.state.clock()))


@router.patch("/{task_id}")
def update_task(
    task_id: TaskId, edits: TaskEdits, request: Request, account: ConnectedAccount, session: DatabaseSession,
) -> TaskDetails:
    now = request.app.state.clock()
    try:
        task = edit_task(session, account.id, task_id, edits, now=now)
    except TaskNotFound:
        raise HTTPException(404, "Task is unavailable.") from None
    except InvalidTaskTransition as error:
        raise HTTPException(409, str(error)) from None
    details = _task_details(task, ist_now(now))
    session.commit()
    return details


@router.post("/{task_id}/{action}")
def change_task(
    task_id: TaskId, action: TaskAction, request: Request,
    account: ConnectedAccount, session: DatabaseSession,
) -> TaskDetails:
    now = request.app.state.clock()
    try:
        task = apply_task_action(session, account.id, task_id, action, now=now)
    except TaskNotFound:
        raise HTTPException(404, "Task is unavailable.") from None
    except InvalidTaskTransition as error:
        raise HTTPException(409, str(error)) from None
    details = _task_details(task, ist_now(now))
    session.commit()
    return details
