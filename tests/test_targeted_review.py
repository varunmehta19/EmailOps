"""Reproduce the independent review findings without live providers."""

from datetime import date, datetime, timezone
from time import monotonic, sleep
from unittest.mock import Mock

import pytest

from app.auth import MicrosoftAuth
from app.models import Task, TaskStatus
from app.reminder_service import reconcile_reminders
from app.sync_jobs import SyncCoordinator
from test_local_api import _HEADERS, _TOKEN, _client, create_app
from test_personal_task_persistence import _OTHER, _SELF, _rows, _service, _store, _task
from test_preprocessing_integration import database_context
from test_real_email_extraction import active_db, collect
from test_task_reconciliation import _reply, _source


def test_pending_thread_is_processed_before_its_cancellation(active_db):
    source = _store(active_db, "Varun, send the report.", conversationId="thread")
    reply = _reply(active_db, "Cancel the request to send the report.")
    service = _service([])
    result = _service([_task("send the report", "Varun")]).extractor
    original = service.extractor.extract_outlook_email
    service.extractor.extract_outlook_email = lambda *args, **kwargs: (
        result.extract_outlook_email(*args, **kwargs) if kwargs["email_id"] == source.id
        else original(*args, **kwargs)
    )
    assert [item["email_id"] for item in collect(service, source.user_id)] == [source.id, reply.id]
    assert _rows(active_db, source.id)[0].status == TaskStatus.DISMISSED


def test_known_owner_with_unresolved_positive_condition_requires_review(active_db):
    email = _store(active_db, "Varun, send the report if the client approves.")
    collect(_service([_task("send the report", "Varun")]), email.user_id)
    task, = _rows(active_db, email.id)
    assert task.needs_review and any("condition" in reason for reason in task.review_reasons)


@pytest.mark.parametrize(("wording", "quote", "day", "alternatives"), [
    ("from 18 December 2026 through 21 December 2026", "18 December 2026", 21, None),
    ("18 December 2026 to 21 December 2026", "18 December 2026", 21, None),
    ("by 18 or 21 December 2026", "18 or 21 December 2026", 18, ["2026-12-18", "2026-12-21"]),
])
def test_ranges_and_shared_month_options(active_db, wording, quote, day, alternatives):
    email = _store(active_db, f"Varun, send the report {wording}.")
    collect(_service([_task("send the report", "Varun", quote)]), email.user_id)
    task, = _rows(active_db, email.id)
    assert task.due_date == date(2026, 12, day)
    assert task.deadline_alternatives == alternatives


def test_range_reminder_uses_start_but_due_today_and_overdue_use_end(active_db):
    email = _store(active_db, "Varun, send the report from 18 December 2026 through 21 December 2026.")
    collect(_service([_task("send the report", "Varun", "18 December 2026")]), email.user_id)
    with active_db[0].begin() as session:
        for day, expected in ((17, ["Range Starts Tomorrow"]), (18, []), (20, []),
                              (21, ["Due Today"]), (22, ["Overdue"])):
            _, active = reconcile_reminders(session, email.user_id, datetime(2026, 12, day, 6, tzinfo=timezone.utc))
            assert [item.label for item in active] == expected
            assert all(item.task.due_date == date(2026, 12, 21) for item in active)


def test_cc_only_cancellation_cannot_modify_personal_task(active_db):
    source, _ = _source(active_db)
    _reply(active_db, "Cancel the request to send the report.", to=(_OTHER,), cc=(_SELF,))
    result, = collect(_service([]), source.user_id)
    assert result["reconciled_tasks"] == 0
    assert _rows(active_db, source.id)[0].status == TaskStatus.PENDING


def test_unrelated_legacy_owner_is_protected(active_db):
    source, task = _source(active_db)
    with active_db[0].begin() as session:
        session.get(Task, task.id).owner = _OTHER[0]
    _reply(active_db, "Cancel the request to send the report.")
    assert collect(_service([]), source.user_id)[0]["reconciled_tasks"] == 0
    assert _rows(active_db, source.id)[0].status == TaskStatus.PENDING


def test_failed_silent_authentication_offers_explicit_reconnect():
    address = "targeted@example.invalid"
    auth = MicrosoftAuth.__new__(MicrosoftAuth)
    auth.allow_interactive = False
    auth.expected_address = address
    auth.scopes = ["Mail.Read", "User.Read"]
    auth.client = Mock()
    auth.client.get_accounts.return_value = [{"username": address}]
    auth.client.acquire_token_silent.return_value = None
    auth.client.acquire_token_silent_with_error.return_value = {"error": "invalid_grant"}
    jobs = SyncCoordinator(lambda *_: auth.get_access_token())
    sign_in = Mock()
    sign_in.start.return_value = {"state": "starting"}
    application = create_app(account_reader=lambda: address, sync_factory=lambda: jobs,
                             sign_in_factory=lambda: sign_in, token_loader=lambda: _TOKEN)
    with _client(application, headers=_HEADERS) as client:
        jobs.start(address)
        deadline = monotonic() + 3
        while jobs.snapshot(address).state == "running" and monotonic() < deadline:
            sleep(.01)
        assert jobs.snapshot(address).state == "reauth_required"
        assert client.get("/account").json()["state"] == "reauth_required"
        assert client.post("/account/sign-in").status_code == 202
