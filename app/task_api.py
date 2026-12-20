"""Expose the account's approved task interactions through the local API."""

import re
from datetime import date, datetime, timezone
from typing import Annotated
from urllib.parse import parse_qsl, unquote, urlsplit

from fastapi import APIRouter, HTTPException, Path, Query, Request
from pydantic import BaseModel
from sqlalchemy import select

from app.api_dependencies import ConnectedAccount, DatabaseSession
from app.models import Task, TaskPriority, TaskStatus
from app.real_email_gate import contains_application_secret
from app.task_lifecycle import InvalidTaskTransition, TaskAction, TaskEdits, TaskNotFound, apply_task_action, edit_task
from app.task_queries import TaskFilters, load_task_view, select_tasks
from app.task_timing import DeadlineStatus, TaskTiming, classify_task, ist_now


router = APIRouter(prefix="/tasks")
TaskId = Annotated[int, Path(gt=0)]
_OUTLOOK_HOSTS = {
    "outlook.live.com", "outlook.office.com", "outlook.office365.com", "outlook.cloud.microsoft",
}
_ITEM = re.compile(r"[A-Za-z0-9_+=/-]+")
_DEEP_LINK = re.compile(r"/mail(?:/\d+)?/(?:id|deeplink/read)/([^/]+)/?")


def safe_outlook_link(value: str | None) -> str | None:
    if (
        not value or len(value) > 4096 or "\\" in value
        or any(character.isspace() or ord(character) < 32 for character in value)
        or contains_application_secret(value)
    ):
        return None
    try:
        link = urlsplit(value)
        if (
            link.scheme != "https" or link.hostname not in _OUTLOOK_HOSTS or link.port not in (None, 443)
            or link.username is not None or link.password is not None or link.fragment
        ):
            return None
        pairs = parse_qsl(link.query, keep_blank_values=True, strict_parsing=True, max_num_fields=5)
        options = {key.casefold(): field for key, field in pairs}
        if len(pairs) != len(options) or options.get("ispopout", "1") not in ("0", "1"):
            return None
        if link.path.casefold().rstrip("/") == "/owa":
            if (
                set(options) <= {"itemid", "exvsurl", "viewmodel", "ispopout"}
                and options.get("exvsurl", "1") in ("0", "1")
                and options.get("viewmodel", "ReadMessageItem") == "ReadMessageItem"
                and _ITEM.fullmatch(options.get("itemid", ""))
            ):
                return value
        elif match := _DEEP_LINK.fullmatch(link.path):
            if set(options) <= {"ispopout"} and _ITEM.fullmatch(unquote(match[1])):
                return value
    except ValueError:
        return None
    return None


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
    )


def _task_details(task: Task, today: date) -> TaskDetails:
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
    today = ist_now(request.app.state.clock()).date()
    tasks = load_task_view(session, account.id, filters.view)
    selected = select_tasks(tasks, filters, today)
    return TaskList(
        items=[task_card(task, timing) for task, timing in selected],
        total=len(tasks), matched=len(selected),
    )


@router.get("/{task_id}")
def task_detail(
    task_id: TaskId, request: Request, account: ConnectedAccount, session: DatabaseSession,
) -> TaskDetails:
    task = session.scalar(select(Task).where(Task.id == task_id, Task.user_id == account.id))
    if task is None:
        raise HTTPException(404, "Task is unavailable.")
    return _task_details(task, ist_now(request.app.state.clock()).date())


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
    details = _task_details(task, ist_now(now).date())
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
    details = _task_details(task, ist_now(now).date())
    session.commit()
    return details
