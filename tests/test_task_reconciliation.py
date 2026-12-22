"""Exercise explicit same-thread changes and boundaries on disposable MySQL."""

from datetime import date, time

import pytest

import app.real_email_service as processing
from app.email_service import EmailService
from app.models import Email, EmailStatus, Task, TaskStatus
from app.task_lifecycle import TaskAction, TaskEdits, apply_task_action, edit_task
from test_personal_task_persistence import _rows, _service, _store, _task
from test_preprocessing_integration import database_context
from test_real_email_extraction import active_db, collect


_ACTION = "send the report"


def _source(active_db, *, message_id="original"):
    email = _store(active_db, "Varun, send the report by 18 December 2026.",
                   message_id=message_id, conversationId="thread")
    collect(_service([_task(_ACTION, "Varun", "18 December 2026")]), email.user_id)
    return email, _rows(active_db, email.id)[0]


def _reply(active_db, text, *, message_id="reply", **extra):
    options = {"conversationId": "thread", "receivedDateTime": "2026-12-12T10:00:00Z"}
    return _store(active_db, text, message_id=message_id, **(options | extra))


def test_revise_grounded_deadline_and_still_save_independent_action(active_db):
    source, original = _source(active_db)
    statement = "The deadline for send the report is now 21 December 2026"
    reply = _reply(active_db, f"{statement}. Varun, check the dashboard.")
    outcome, = collect(_service([_task(statement), _task("check the dashboard", "Varun")]), source.user_id)
    assert outcome["reconciled_tasks"] == outcome["persisted_tasks"] == 1
    revised, = _rows(active_db, source.id)
    assert (revised.id, revised.email_id, revised.due_date) == (original.id, source.id, date(2026, 12, 21))
    assert revised.llm_raw["due_date"] == "2026-12-18"
    assert revised.llm_raw["latest_reconciliation"]["email_id"] == reply.id
    assert [task.title for task in _rows(active_db, reply.id)] == ["Check the dashboard"]


def test_timed_deadline_persists_and_manual_removal_survives_reprocessing(active_db):
    source = _store(active_db, "Varun, send the report tomorrow at 5 PM.", conversationId="thread")
    collect(_service([_task(_ACTION, "Varun", "tomorrow at 5 PM")]), source.user_id)
    task, = _rows(active_db, source.id)
    assert task.due_time == time(17)
    _reply(active_db, "Send the report by 21st Dec. 26 at 6 PM instead.")
    assert collect(_service([]), source.user_id)[0]["reconciled_tasks"] == 1
    revised, = _rows(active_db, source.id)
    assert (revised.id, revised.due_date, revised.due_time) == (task.id, date(2026, 12, 21), time(18))
    with active_db[0].begin() as session:
        edit_task(session, task.user_id, task.id, TaskEdits(due_time=None))
        session.get(Email, source.id).status = EmailStatus.PENDING
    collect(_service([_task(_ACTION, "Varun", "tomorrow at 5 PM")]), source.user_id)
    _reply(active_db, "Send the report by 22 December 2026 at 7 PM instead.", message_id="new-timed",
           receivedDateTime="2026-12-13T10:00:00Z")
    assert collect(_service([]), source.user_id)[0]["reconciled_tasks"] == 0
    preserved, = _rows(active_db, source.id)
    assert preserved.id == task.id and preserved.due_date == date(2026, 12, 21)
    assert preserved.due_time is None and preserved.due_date_locked


def test_cancel_keeps_task_source_until_existing_purge_removes_it(active_db):
    source, original = _source(active_db)
    reply = _reply(active_db, "Cancel the request to send the report.")
    outcome, = collect(_service([]), source.user_id)
    assert outcome["reconciled_tasks"] == 1
    task, = _rows(active_db, source.id)
    assert task.status == TaskStatus.DISMISSED and task.email_id == source.id
    assert not _rows(active_db, reply.id)
    with active_db[0].begin() as session:
        EmailService.delete_locked_email(session, session.get(Email, source.id))
    with active_db[0]() as session:
        assert session.get(Task, original.id) is None
        assert session.get(Email, reply.id).status == EmailStatus.PROCESSED


@pytest.mark.parametrize("subject", ["Re: Synthetic report", "Fw: Synthetic report"])
def test_explicit_exact_restatement_keeps_completed_and_edited_source(active_db, subject):
    source, original = _source(active_db)
    with active_db[0].begin() as session:
        edit_task(session, source.user_id, original.id, TaskEdits(title="My edited report"))
        apply_task_action(session, source.user_id, original.id, TaskAction.DONE)
    body = "Reminder: Varun, send the report by 18 December 2026. Varun, check the dashboard."
    if subject.startswith("Fw:"):
        body += "\nFrom: Sender <sender@example.invalid>\nSent: December 11, 2026\nTo: Varun\nSubject: Report\nFor reference."
    reply = _reply(active_db, body, subject=subject)
    result, = collect(_service([
        _task(_ACTION, "Varun", "18 December 2026"), _task("check the dashboard", "Varun"),
    ]), source.user_id)
    assert result["persisted_tasks"] == 1
    assert [task.title for task in _rows(active_db, reply.id)] == ["Check the dashboard"]
    task, = _rows(active_db, source.id)
    assert (task.title, task.status) == ("My edited report", TaskStatus.DONE)


@pytest.mark.parametrize("text", [
    "Reminder: Varun, send the report by 18 December 2026 for the second team.",
    "Reminder: Varun, send the report by 21 December 2026.",
    "Varun, send the report by 18 December 2026.",
])
def test_related_but_distinct_or_unmarked_work_stays_separate(active_db, text):
    source, _ = _source(active_db)
    reply = _reply(active_db, text)
    day = "21 December 2026" if "21 December" in text else "18 December 2026"
    result, = collect(_service([_task(_ACTION, "Varun", day)]), source.user_id)
    assert result["persisted_tasks"] == 1
    assert len(_rows(active_db, reply.id)) == 1


def test_explicit_reminder_with_multiple_matching_sources_is_retained(active_db):
    source, _ = _source(active_db)
    _source(active_db, message_id="independent-original")
    reply = _reply(active_db, "Reminder: Varun, send the report by 18 December 2026.")
    response, = collect(_service([_task(_ACTION, "Varun", "18 December 2026")]), source.user_id)
    assert response["persisted_tasks"] == 1
    assert len(_rows(active_db, reply.id)) == 1


def test_deadline_and_priority_overrides_and_closed_tasks_are_protected(active_db):
    source, original = _source(active_db)
    with active_db[0].begin() as session:
        edit_task(session, source.user_id, original.id, TaskEdits(
            deadlines=["2026-12-29"], priority="normal", title="My revised title"
        ))
    _reply(active_db, "Send the report by 21 December 2026 instead.")
    assert collect(_service([]), source.user_id)[0]["reconciled_tasks"] == 0
    _reply(active_db, "The priority for send the report is now urgent.", message_id="urgency")
    assert collect(_service([]), source.user_id)[0]["reconciled_tasks"] == 0
    with active_db[0].begin() as session:
        apply_task_action(session, source.user_id, original.id, TaskAction.DONE)
    _reply(active_db, "Cancel send the report.", message_id="cancel")
    assert collect(_service([]), source.user_id)[0]["reconciled_tasks"] == 0
    task, = _rows(active_db, source.id)
    assert task.status == TaskStatus.DONE
    assert (task.title, task.due_date, task.priority) == ("My revised title", date(2026, 12, 29), "normal")


def test_urgency_revision_updates_current_state_without_changing_extracted_priority(active_db):
    source, _ = _source(active_db)
    _reply(active_db, "The priority for send the report is now urgent.")
    assert collect(_service([]), source.user_id)[0]["reconciled_tasks"] == 1
    updated, = _rows(active_db, source.id)
    assert updated.explicit_urgency and updated.priority == "high"
    assert updated.extracted_priority == "normal" and updated.llm_raw["priority"] == "normal"


def test_revisions_use_grounded_original_action_and_independent_field_order(active_db):
    source = _store(active_db, "Varun, send the report by 18 December 2026.", conversationId="thread")
    collect(_service([dict(_task(_ACTION, "Varun", "18 December 2026"), title="Submit report")]), source.user_id)
    _reply(active_db, "The priority for send the report is now urgent.",
           receivedDateTime="2026-12-14T10:00:00Z")
    assert collect(_service([]), source.user_id)[0]["reconciled_tasks"] == 1
    change = _reply(active_db, "Send the report by 21 December 2026 instead.", message_id="late-arrival",
                    receivedDateTime="2026-12-13T10:00:00Z")
    outcome, = collect(_service([_task(_ACTION, "Varun", "21 December 2026")]), source.user_id)
    assert outcome["reconciled_tasks"] == 1 and outcome["persisted_tasks"] == 0
    _reply(active_db, "Send the report by 20 December 2026 instead.", message_id="older-arrival")
    assert collect(_service([]), source.user_id)[0]["reconciled_tasks"] == 0
    task, = _rows(active_db, source.id)
    assert task.title == "Submit report" and task.explicit_urgency and task.due_date == date(2026, 12, 21)
    assert task.llm_raw["reconciliation_by_field"]["deadline"]["email_id"] == change.id


@pytest.mark.parametrize(("text", "metadata"), [
    ("Cancel send the report if the supplier confirms.", {}),
    ("Send the report by 21 December 2026 instead. Send the report by 22 December 2026 instead.", {}),
    ("Cancel send the report.", {"conversationId": "other-thread"}),
    ("Cancel send the report.", {"conversationId": "THREAD"}),
    ("Cancel send the report.", {"from": {"emailAddress": {"address": "other@example.invalid"}}}),
])
def test_conditional_conflicting_or_unrelated_updates_are_ignored(active_db, text, metadata):
    source, _ = _source(active_db)
    _reply(active_db, text, **metadata)
    assert collect(_service([]), source.user_id)[0]["reconciled_tasks"] == 0
    task, = _rows(active_db, source.id)
    assert (task.status, task.due_date) == (TaskStatus.PENDING, date(2026, 12, 18))


def test_reconciliation_writes_roll_back_with_processing_failure(active_db, monkeypatch):
    source, _ = _source(active_db)
    reply = _reply(active_db, "The priority for send the report is now urgent.")

    def fail(session, *args, **kwargs):
        session.flush()
        raise RuntimeError("Synthetic persistence failure")

    monkeypatch.setattr(processing, "persist_personal_tasks", fail)
    with pytest.raises(RuntimeError, match="Synthetic persistence failure"):
        collect(_service([]), source.user_id)
    task, = _rows(active_db, source.id)
    assert not task.explicit_urgency and "latest_reconciliation" not in task.llm_raw
    with active_db[0]() as session:
        assert session.get(Email, reply.id).status == EmailStatus.PENDING
