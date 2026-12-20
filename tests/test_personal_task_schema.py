"""Verify the additive metadata and account constraints on MySQL."""

from datetime import date, datetime, timedelta

import pytest
from sqlalchemy.exc import IntegrityError, OperationalError

from app.models import Reminder, Task, User
from test_preprocessing_integration import database_context, get_email, make_message, persist_message


@pytest.fixture
def task_context(database_context):
    sessions, user_id = database_context
    persist_message(database_context, make_message())
    email_id = get_email(database_context).id
    with sessions.begin() as session:
        task = Task(
            user_id=user_id, email_id=email_id, title="Send synthetic report",
            source="llm", dedupe_hash="a" * 64,
        )
        session.add(task)
        session.flush()
        task_id = task.id
    return sessions, user_id, task_id


def test_defaults_and_explicit_sync_off(task_context):
    sessions, user_id, task_id = task_context
    with sessions.begin() as session:
        task = session.get(Task, task_id)
        assert task.status == "pending"
        assert task.notes is task.deadline_alternatives is task.review_reasons is None
        assert not (
            task.needs_review or task.deadline_unclear or task.due_date_locked
            or task.explicit_urgency or task.explicit_non_urgency
        )
        user = session.get(User, user_id)
        assert user.auto_sync_minutes == 5
        assert user.deadline_reminders_enabled and user.overdue_reminders_enabled
        assert user.appearance == "system" and user.notification_batch is None
        user.auto_sync_minutes = None
    with sessions.begin() as session:
        user = session.get(User, user_id)
        assert user.auto_sync_minutes is None
        explicitly_off = User(ms_email="off@example.invalid", auto_sync_minutes=None)
        session.add(explicitly_off)
        session.flush()
        session.refresh(explicitly_off)
        assert explicitly_off.auto_sync_minutes is None


@pytest.mark.parametrize(("field", "value"), [("auto_sync_minutes", 7), ("appearance", "custom")])
def test_unsupported_preferences_are_rejected(task_context, field, value):
    sessions, user_id, _ = task_context
    with pytest.raises(OperationalError, match=f"ck_users_{field}") as failure, sessions.begin() as session:
        setattr(session.get(User, user_id), field, value)
        session.flush()
    assert failure.value.orig.args[0] == 3819


def test_each_task_has_at_most_one_reminder_per_batch(task_context):
    sessions, _, task_id = task_context
    scheduled = datetime(2026, 12, 14, 3, 30)
    batch = date(2026, 12, 14)
    with sessions.begin() as session:
        session.add_all([
            Reminder(task_id=task_id, kind="due_soon", remind_at=scheduled),
            Reminder(task_id=task_id, kind="overdue", remind_at=scheduled),
            Reminder(task_id=task_id, kind="due_soon", remind_at=scheduled + timedelta(hours=1),
                     notification_batch=batch),
        ])
    with pytest.raises(IntegrityError), sessions.begin() as session:
        session.add(Reminder(
            task_id=task_id, kind="overdue", remind_at=scheduled + timedelta(hours=2),
            notification_batch=batch,
        ))
        session.flush()


def test_task_source_and_dedupe_constraints_remain_in_force(task_context):
    sessions, user_id, task_id = task_context
    with sessions.begin() as session:
        other_user = User(ms_email="other-owner@example.invalid")
        session.add(other_user)
        session.flush()
        other_id = other_user.id
        email_id = session.get(Task, task_id).email_id
    for owner, digest in ((other_id, "b" * 64), (user_id, "a" * 64)):
        with pytest.raises(IntegrityError), sessions.begin() as session:
            session.add(Task(
                user_id=owner, email_id=email_id, title="Synthetic duplicate",
                source="llm", dedupe_hash=digest,
            ))
            session.flush()
