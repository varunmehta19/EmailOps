"""Exercise reminder generation in rollback-isolated MySQL sessions."""

from datetime import date, datetime, timezone

import pytest
from sqlalchemy import select

from app.models import Reminder, Task, User
from app.reminder_service import reconcile_reminders, reminder_batch
from test_personal_task_schema import task_context
from test_preprocessing_integration import database_context


_NOW = datetime(2026, 12, 14, 5, tzinfo=timezone.utc)


@pytest.mark.parametrize(("due", "alternatives", "expected"), [
    (14, None, "Due Today"),
    (15, None, "Due Tomorrow"),
    (13, None, "Overdue"),
    (13, ["2026-12-13", "2026-12-15"], "Potentially Overdue"),
    (16, None, None),
    (None, None, None),
])
def test_categories_and_repeat_generation(task_context, due, alternatives, expected):
    sessions, account, task_id = task_context
    with sessions.begin() as session:
        task = session.get(Task, task_id)
        task.due_date = date(2026, 12, due) if due else None
        task.deadline_alternatives = alternatives
        task.priority_locked = True
        task.priority = "low"
        batch, initial = reconcile_reminders(session, account, _NOW)
        assert batch == date(2026, 12, 14)
        assert [item.label for item in initial] == ([expected] if expected else [])
        _, repeated = reconcile_reminders(session, account, _NOW)
        assert [item.reminder.id for item in repeated] == [item.reminder.id for item in initial]


def test_settings_and_task_lifecycle_reconcile_the_same_row(task_context):
    sessions, account, task_id = task_context
    with sessions.begin() as session:
        user = session.get(User, account)
        task = session.get(Task, task_id)
        task.due_date = date(2026, 12, 13)
        user.overdue_reminders_enabled = False
        assert reconcile_reminders(session, account, _NOW)[1] == []
        user.overdue_reminders_enabled = True
        first, = reconcile_reminders(session, account, _NOW)[1]
        first.reminder.read_at = _NOW.replace(tzinfo=None)
        user.overdue_reminders_enabled = False
        assert reconcile_reminders(session, account, _NOW)[1] == []
        assert not first.reminder.sent
        user.overdue_reminders_enabled = True
        restored, = reconcile_reminders(session, account, _NOW)[1]
        assert restored.reminder.id == first.reminder.id and restored.reminder.read_at is not None
        task.needs_review = True
        assert not reconcile_reminders(session, account, _NOW)[1]
        task.needs_review = False
        task.status = "dismissed"
        assert not reconcile_reminders(session, account, _NOW)[1]
        task.status = "pending"
        task.due_date = date(2026, 12, 15)
        current, = reconcile_reminders(session, account, _NOW)[1]
        assert current.reminder.id == first.reminder.id and current.label == "Due Tomorrow"
        task.status = "done"
        assert not reconcile_reminders(session, account, _NOW)[1]


def test_batch_and_legacy_rows_are_independent(task_context):
    sessions, account, task_id = task_context
    before = datetime(2027, 1, 1, 3, 29, tzinfo=timezone.utc)
    boundary = datetime(2027, 1, 1, 3, 30, tzinfo=timezone.utc)
    assert reminder_batch(before) == date(2026, 12, 31)
    assert reminder_batch(boundary) == date(2027, 1, 1)
    with sessions.begin() as session:
        session.get(Task, task_id).due_date = date(2026, 12, 31)
        legacy = Reminder(task_id=task_id, kind="overdue", remind_at=boundary.replace(tzinfo=None), sent=True)
        session.add(legacy)
        old, = reconcile_reminders(session, account, before)[1]
        new, = reconcile_reminders(session, account, boundary)[1]
        assert old.reminder.id != new.reminder.id != legacy.id
        assert legacy.notification_batch is None and legacy.sent
        assert new.reminder.remind_at > legacy.remind_at
        current, items = reconcile_reminders(session, account, before)
        assert current == date(2027, 1, 1)
        assert items[0].reminder.id == new.reminder.id


def test_clear_marker_suppresses_same_batch_regeneration(task_context):
    sessions, account, task_id = task_context
    with sessions.begin() as session:
        task = session.get(Task, task_id)
        task.due_date = date(2026, 12, 15)
        current, = reconcile_reminders(session, account, _NOW)[1]
        current.reminder.cleared_at = _NOW.replace(tzinfo=None)
        assert not reconcile_reminders(session, account, _NOW)[1]
        assert len(session.scalars(select(Reminder).where(Reminder.task_id == task_id)).all()) == 1


def test_deadline_and_overdue_preferences_are_independent(task_context):
    sessions, account, task_id = task_context
    with sessions.begin() as session:
        primary = session.get(Task, task_id)
        primary.due_date = date(2026, 12, 15)
        overdue = Task(
            user_id=account, email_id=primary.email_id, source="llm", title="Synthetic overdue",
            due_date=date(2026, 12, 13), dedupe_hash="b" * 64,
        )
        session.add(overdue)
        user = session.get(User, account)
        user.deadline_reminders_enabled = False
        _, first = reconcile_reminders(session, account, _NOW)
        assert [item.label for item in first] == ["Overdue"]
        user.overdue_reminders_enabled = False
        user.deadline_reminders_enabled = True
        _, result = reconcile_reminders(session, account, _NOW)
        assert [item.label for item in result] == ["Due Tomorrow"]
        user.deadline_reminders_enabled = False
        assert reconcile_reminders(session, account, _NOW)[1] == []
