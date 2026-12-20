"""Verify lifecycle and editing through real MySQL transactions."""

from datetime import date, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.models import Task, TaskStatus, User
from app.task_lifecycle import (
    InvalidTaskTransition, TaskAction, TaskEdits, TaskNotFound, apply_task_action, edit_task,
)
from test_personal_task_schema import task_context
from test_preprocessing_integration import database_context


def test_complete_and_reopen_use_utc_and_are_idempotent(task_context):
    sessions, account, key = task_context
    local = datetime(2026, 12, 14, 9, tzinfo=timezone(timedelta(hours=5, minutes=30)))
    with sessions.begin() as session:
        task = apply_task_action(session, account, key, TaskAction.DONE, now=local)
        assert task.status is TaskStatus.DONE
        assert task.completed_at == datetime(2026, 12, 14, 3, 30)
    with sessions.begin() as session:
        task = apply_task_action(session, account, key, TaskAction.DONE, now=local + timedelta(days=1))
        assert task.completed_at == datetime(2026, 12, 14, 3, 30)
    with sessions.begin() as session:
        task = apply_task_action(session, account, key, TaskAction.REOPEN)
        assert task.status is TaskStatus.PENDING and task.completed_at is None
        assert apply_task_action(session, account, key, TaskAction.REOPEN).completed_at is None


def test_review_discard_restore_and_confirmation_keep_original_data(task_context):
    sessions, account, key = task_context
    original = {"title": "Original title", "owner": None}
    with sessions.begin() as session:
        task = session.get(Task, key)
        task.needs_review = True
        task.llm_raw = original
    with sessions.begin() as session:
        with pytest.raises(InvalidTaskTransition):
            apply_task_action(session, account, key, TaskAction.DONE)
        task = edit_task(session, account, key, TaskEdits(title="My title", notes="Local only"))
        assert task.needs_review
        assert apply_task_action(session, account, key, TaskAction.DISCARD).status is TaskStatus.DISMISSED
        assert apply_task_action(session, account, key, TaskAction.DISCARD).status is TaskStatus.DISMISSED
    with sessions.begin() as session:
        task = apply_task_action(session, account, key, TaskAction.RESTORE)
        assert task.status is TaskStatus.PENDING and task.needs_review
        task = apply_task_action(session, account, key, TaskAction.CONFIRM)
        assert not task.needs_review and task.owner == session.get(User, account).ms_email
        assert apply_task_action(session, account, key, TaskAction.CONFIRM).owner == task.owner
        assert task.llm_raw == original and task.title == "My title"
        assert task.notes == "Local only"


def test_move_to_review_preserves_existing_task_and_allows_reconfirmation(task_context):
    sessions, account_id, task_id = task_context
    with sessions.begin() as session:
        task = apply_task_action(session, account_id, task_id, TaskAction.REVIEW)
        title, deadline = task.title, task.due_date
        assert task.needs_review and task.review_reasons == ["You marked this task for review."]
        assert apply_task_action(session, account_id, task_id, TaskAction.REVIEW) is task
        assert apply_task_action(session, account_id, task_id, TaskAction.CONFIRM) is task
        assert not task.needs_review and (task.title, task.due_date) == (title, deadline)


def test_edit_deadlines_and_priority_with_explicit_locks(task_context):
    sessions, account, key = task_context
    with sessions.begin() as session:
        original = session.get(Task, key)
        original.extracted_priority = "normal"
        source = original.email_id
        dedupe = original.dedupe_hash
        task = edit_task(session, account, key, TaskEdits(
            deadlines=["2026-12-21", "2026-12-18", "2026-12-18"],
            priority="low",
        ))
        assert task.due_date == date(2026, 12, 18)
        assert task.deadline_alternatives == ["2026-12-18", "2026-12-21"]
        assert task.due_date_locked and task.priority_locked and task.priority == "low"
        task = edit_task(session, account, key, TaskEdits(deadlines=None, priority="automatic"))
        assert task.due_date is None and task.deadline_alternatives is None
        assert task.due_date_locked and not task.priority_locked and task.priority == "normal"
        assert (task.email_id, task.dedupe_hash) == (source, dedupe)


def test_invalid_transition_edits_and_cross_account_access(task_context):
    sessions, account, key = task_context
    with sessions.begin() as session:
        with pytest.raises(TaskNotFound):
            apply_task_action(session, account + 1000000, key, TaskAction.DONE)
        with pytest.raises(TaskNotFound):
            edit_task(session, account + 1000000, key, TaskEdits(notes="Unauthorized"))
        with pytest.raises(ValueError, match="timezone"):
            apply_task_action(session, account, key, TaskAction.DONE, now=datetime(2026, 12, 14))
        assert session.get(Task, key).status is TaskStatus.PENDING
        apply_task_action(session, account, key, TaskAction.DONE)
    with sessions.begin() as session:
        with pytest.raises(InvalidTaskTransition):
            edit_task(session, account, key, TaskEdits(title="Closed"))
        for action in (TaskAction.DISCARD, TaskAction.RESTORE, TaskAction.CONFIRM):
            with pytest.raises(InvalidTaskTransition):
                apply_task_action(session, account, key, action)


@pytest.mark.parametrize("payload", [
    {"title": " "}, {"title": None}, {"priority": None}, {"priority": "urgent"},
    {"owner": "Other person"}, {"status": "done"}, {"email_id": 2},
    {"deadlines": [1]}, {"deadlines": ["2026-02-30"]}, {"deadlines": "2026-12-14"},
])
def test_task_edits_reject_invalid_or_immutable_fields(payload):
    with pytest.raises(ValidationError):
        TaskEdits.model_validate(payload)
