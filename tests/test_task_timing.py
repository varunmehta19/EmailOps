"""Verify IST boundaries and shared priority/deadline policy."""

from datetime import date, datetime, timezone

import pytest

from app.models import Task, TaskPriority, TaskStatus
from app.task_lifecycle import TaskAction, TaskEdits, apply_task_action, edit_task
from app.task_timing import DeadlineStatus, classify_task, ist_now, refresh_task_priority
from test_personal_task_schema import task_context
from test_preprocessing_integration import database_context


_DAY = date(2026, 12, 14)


@pytest.mark.parametrize(("days", "status", "priority"), [
    ([], DeadlineStatus.NO_DEADLINE, TaskPriority.NORMAL),
    (["2026-12-13"], DeadlineStatus.OVERDUE, TaskPriority.HIGH),
    (["2026-12-13", "2026-12-12"], DeadlineStatus.OVERDUE, TaskPriority.HIGH),
    (["2026-12-14", "2026-12-13"], DeadlineStatus.POTENTIALLY_OVERDUE, TaskPriority.HIGH),
    (["2026-12-18", "2026-12-14"], DeadlineStatus.DUE_TODAY, TaskPriority.HIGH),
    (["2026-12-15"], DeadlineStatus.UPCOMING, TaskPriority.HIGH),
    (["2026-12-16"], DeadlineStatus.UPCOMING, TaskPriority.NORMAL),
])
def test_deadline_categories_use_the_complete_sorted_set(days, status, priority):
    task = Task(status=TaskStatus.PENDING, deadline_alternatives=days, due_date=None)
    timing = classify_task(task, _DAY)
    assert timing.status is status and timing.priority is priority
    assert timing.effective_date == (date.fromisoformat(min(days)) if days else None)


def test_midnight_in_ist_updates_priority_without_utc_date_change():
    before = ist_now(datetime(2026, 12, 13, 18, 29, tzinfo=timezone.utc)).date()
    after = ist_now(datetime(2026, 12, 13, 18, 30, tzinfo=timezone.utc)).date()
    task = Task(status=TaskStatus.PENDING, due_date=date(2026, 12, 15), extracted_priority="low")
    assert (before, after) == (date(2026, 12, 13), _DAY)
    assert classify_task(task, before).priority == TaskPriority.NORMAL
    assert classify_task(task, after).priority == TaskPriority.HIGH
    assert task.extracted_priority == "low"


def test_manual_priority_is_independent_from_classification_and_urgency():
    task = Task(
        status=TaskStatus.PENDING, needs_review=True, due_date=_DAY,
        explicit_non_urgency=True, priority_locked=True, priority=TaskPriority.LOW,
    )
    timing = classify_task(task, _DAY)
    assert timing.priority is TaskPriority.LOW and timing.status is DeadlineStatus.DUE_TODAY
    task.priority_locked = False
    assert classify_task(task, _DAY).priority is TaskPriority.HIGH
    task.due_date = None
    assert classify_task(task, _DAY).priority is TaskPriority.LOW
    task.explicit_urgency = True
    assert classify_task(task, _DAY).priority is TaskPriority.HIGH


def test_unresolved_deadline_has_no_effective_date_and_closed_history_is_stable():
    task = Task(status=TaskStatus.PENDING, deadline_unclear=True, deadline_alternatives=["unknown"])
    assert classify_task(task, _DAY).status is DeadlineStatus.NO_DEADLINE
    task.status = TaskStatus.DONE
    task.priority = TaskPriority.LOW
    task.due_date = _DAY
    refresh_task_priority(task, _DAY)
    timing = classify_task(task, _DAY)
    assert timing.status is None and timing.priority is TaskPriority.LOW
    assert timing.effective_date == _DAY


def test_lifecycle_freezes_and_reactivates_automatic_priority(task_context):
    sessions, account, task_id = task_context
    early = datetime(2026, 12, 13, 0, tzinfo=timezone.utc)
    after = datetime(2026, 12, 13, 18, 30, tzinfo=timezone.utc)
    with sessions.begin() as session:
        task = edit_task(session, account, task_id, TaskEdits(deadlines=["2026-12-15"]), now=early)
        assert task.priority is TaskPriority.NORMAL
        task = apply_task_action(session, account, task_id, TaskAction.DONE, now=early)
        assert task.priority is TaskPriority.NORMAL
        task = apply_task_action(session, account, task_id, TaskAction.REOPEN, now=after)
        assert task.status is TaskStatus.PENDING and task.priority is TaskPriority.HIGH
