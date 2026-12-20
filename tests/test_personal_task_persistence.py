"""Exercise personal task persistence through the mocked Outlook extraction route."""

from unittest.mock import Mock

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

import app.real_email_service as processing
from app.models import Email, EmailStatus, ProcessingLog, Task, TaskStatus, User
from app.outlook_mailbox import MessageLocation
from test_real_email_extraction import (
    active_db, active_mailbox, collect, provider_reply, sample_body, service_for, store_pending,
)
from test_preprocessing_integration import database_context


_SELF = ("task110-test-mailbox@example.invalid", "Varun Test")
_OTHER = ("rahul@example.invalid", "Rahul Test")


def _recipients(*identities):
    return [{"emailAddress": {"address": address, "name": name}} for address, name in identities]


def _task(action, owner=None, deadline=None):
    return {
        "title": action[0].upper() + action[1:], "owner": owner, "due_date": None, "priority": "normal",
        "requires_review": False,
        "evidence": {"task": action, "owner": owner, "deadline": deadline, "priority": None},
    }


def _store(active_db, body, *, to=(_SELF, _OTHER), cc=(), **metadata):
    sessions, user_id = active_db
    with sessions.begin() as session:
        session.get(User, user_id).display_name = _SELF[1]
    return store_pending(
        active_db, body=sample_body(body), toRecipients=_recipients(*to), ccRecipients=_recipients(*cc),
        **metadata,
    )


def _service(tasks):
    mailbox = active_mailbox()
    mailbox.locate.return_value = MessageLocation("active", recipients=(_SELF, _OTHER))
    return service_for(Mock(return_value=provider_reply({"tasks": tasks})), mailbox)


def _rows(active_db, email_id):
    with active_db[0]() as session:
        return session.scalars(select(Task).where(Task.email_id == email_id).order_by(Task.id)).all()


def test_shared_directives_create_two_personal_tasks_and_keep_source(active_db):
    email = _store(active_db, "Hi Varun, please send the report and also coordinate with Rahul.")
    service = _service([_task("send the report"), _task("coordinate with Rahul")])
    outcome, = collect(service, email.user_id)
    assert outcome["persisted_tasks"] == 2
    rows = _rows(active_db, email.id)
    assert [row.title for row in rows] == ["Send the report", "Coordinate with Rahul"]
    assert all(row.owner == _SELF[1] and not row.needs_review for row in rows)
    assert all(row.user_id == email.user_id and row.email_id == email.id for row in rows)
    assert [row.llm_raw["evidence"]["task"] for row in rows] == [
        "send the report", "coordinate with Rahul"
    ]
    assert not collect(service, email.user_id)
    with active_db[0]() as session:
        assert session.get(Email, email.id).status is EmailStatus.PROCESSED
        assert session.scalar(
            select(func.count()).select_from(ProcessingLog).where(ProcessingLog.email_id == email.id)
        ) == 1


def test_only_self_owned_or_joint_actions_are_stored(active_db):
    email = _store(
        active_db,
        "Varun, prepare the report by Friday. Rahul, update the spreadsheet by Monday. "
        "Varun and Rahul, check the dashboard.",
    )
    outcome, = collect(_service([
        _task("prepare the report", "Varun", "Friday"),
        _task("update the spreadsheet", "Rahul", "Monday"),
        _task("check the dashboard"),
    ]), email.user_id)
    assert outcome["persisted_tasks"] == 2
    personal, shared = _rows(active_db, email.id)
    assert personal.title == "Prepare the report" and personal.due_date is not None
    assert shared.title == "Check the dashboard" and not shared.needs_review
    assert shared.llm_raw["shared_owners"] == ["Varun", "Rahul"]


def test_copying_mailbox_does_not_create_someone_elses_task(active_db):
    email = _store(active_db, "Rahul, update the spreadsheet.", to=(_OTHER,), cc=(_SELF,))
    outcome, = collect(_service([_task("update the spreadsheet", "Rahul")]), email.user_id)
    assert outcome["persisted_tasks"] == 0
    assert not _rows(active_db, email.id)


def test_unknown_owner_goes_to_review_while_unclear_date_alone_does_not(active_db):
    email = _store(
        active_db, "Someone needs to approve the draft. Varun, send the checklist by next Friday."
    )
    outcome, = collect(_service([
        _task("approve the draft"), _task("send the checklist", "Varun", "next Friday"),
        _task("publish the schedule"),
    ]), email.user_id)
    assert outcome["persisted_tasks"] == 2
    uncertain, active = _rows(active_db, email.id)
    assert uncertain.needs_review and uncertain.review_reasons and uncertain.owner is None
    assert not active.needs_review and active.deadline_unclear and active.due_date is None


@pytest.mark.parametrize(("tasks", "outcome", "status"), [
    ([], "no_tasks", EmailStatus.PROCESSED),
    ([{"title": "A malformed result"}], "invalid_response", EmailStatus.FAILED),
])
def test_empty_and_invalid_extraction_record_distinct_outcomes(active_db, tasks, outcome, status):
    email = _store(active_db, "Varun, a synthetic update.")
    result, = collect(_service(tasks), email.user_id)
    assert result["outcome"] == outcome and result["persisted_tasks"] == 0
    assert not _rows(active_db, email.id)
    with active_db[0]() as session:
        assert session.get(Email, email.id).status is status
        assert session.scalar(
            select(ProcessingLog.status).where(ProcessingLog.email_id == email.id)
        ) == outcome


def test_task_failure_rolls_back_tasks_processing_status_and_log(active_db, monkeypatch):
    email = _store(active_db, "Varun, send the report.")
    original = processing.persist_personal_tasks

    def insert_invalid_task(session, source, *args, **kwargs):
        count = original(session, source, *args, **kwargs)
        session.flush()
        assert count == 1
        session.add(Task(
            email_id=source.id, user_id=source.user_id + 1000000, title="Invalid account",
            source="llm", dedupe_hash="z" * 64,
        ))
        return count

    monkeypatch.setattr(processing, "persist_personal_tasks", insert_invalid_task)
    with pytest.raises(IntegrityError):
        collect(_service([_task("send the report", "Varun")]), email.user_id)
    assert not _rows(active_db, email.id)
    with active_db[0]() as session:
        assert session.get(Email, email.id).status is EmailStatus.PENDING
        assert session.scalar(
            select(func.count()).select_from(ProcessingLog).where(ProcessingLog.email_id == email.id)
        ) == 0


def test_replay_with_reordered_results_preserves_manual_values_and_status(active_db):
    email = _store(active_db, "Varun, send the report. Varun, file the request.")
    report, request = _task("send the report", "Varun"), _task("file the request", "Varun")
    assert collect(_service([report, request]), email.user_id)[0]["persisted_tasks"] == 2
    first, second = _rows(active_db, email.id)
    with active_db[0].begin() as session:
        task = session.get(Task, first.id)
        task.title = "My edited title"
        task.notes = "Synthetic personal note"
        task.status = TaskStatus.DONE
        session.get(Email, email.id).status = EmailStatus.FAILED
    replay = collect(_service([request, dict(report, title="Reworded by provider")]), email.user_id,
                     email_id=email.id)
    assert replay[0]["persisted_tasks"] == 0
    first_after, second_after = _rows(active_db, email.id)
    assert (first_after.id, second_after.id) == (first.id, second.id)
    assert (first_after.title, first_after.notes, first_after.status) == (
        "My edited title", "Synthetic personal note", TaskStatus.DONE,
    )


def test_dedupe_does_not_merge_same_title_with_separate_source_actions(active_db):
    email = _store(active_db, "Varun, check the import log. Varun, check the export log.")
    first = dict(_task("check the import log", "Varun"), title="Check log")
    second = dict(_task("check the export log", "Varun"), title="Check log")
    assert collect(_service([first, second, first]), email.user_id)[0]["persisted_tasks"] == 2
    assert len({task.dedupe_hash for task in _rows(active_db, email.id)}) == 2


def test_identical_message_copies_dedupe_but_related_emails_stay_independent(active_db):
    body = "Varun, send the report."
    first = _store(active_db, body, message_id="first-copy",
                   internetMessageId="<copy@example.invalid>", conversationId="same-thread")
    assert collect(_service([_task("send the report", "Varun")]), first.user_id)[0]["persisted_tasks"] == 1
    second = _store(active_db, body, message_id="second-copy",
                    internetMessageId="<copy@example.invalid>", conversationId="same-thread")
    assert collect(_service([_task("send the report", "Varun")]), second.user_id)[0]["persisted_tasks"] == 0
    assert len(_rows(active_db, first.id)) == 1 and not _rows(active_db, second.id)

    third = _store(active_db, body, message_id="independent",
                   internetMessageId="<unrelated@example.invalid>", conversationId="same-thread")
    assert collect(_service([_task("send the report", "Varun")]), third.user_id)[0]["persisted_tasks"] == 1
    assert len(_rows(active_db, third.id)) == 1
