"""Verify dashboard selectors, account settings, and nonblocking sync state."""

from datetime import datetime, timezone
from threading import Event
from time import monotonic, sleep
from unittest.mock import Mock

import pytest

from app.auth import MicrosoftAuth
from app.models import User
from app.sync_jobs import SyncCoordinator
from app.sync_service import SyncService
from app.dashboard_client import sync_failure_message
from test_local_api import _HEADERS, _TOKEN, _client, create_app
from test_preprocessing_integration import database_context
from test_task_api import task_api


def test_dashboard_counts_match_list_selectors(task_api):
    client, _ = task_api
    result = client.get("/dashboard")
    assert result.status_code == 200
    summary = result.json()
    assert {key: summary[key] for key in summary if key != "attention"} == {
        "pending": 3, "due_today": 1, "overdue": 0,
        "potentially_overdue": 0, "high_priority": 2, "needs_review": 1,
    }
    high = client.get("/tasks", params={"priority": "high"}).json()
    assert high["matched"] == summary["high_priority"]
    assert len(summary["attention"]) == 2
    assert {task["id"] for task in summary["attention"]} == {task["id"] for task in high["items"]}


def test_account_preferences_persist_on_refresh_and_are_isolated(task_api, database_context):
    client, _ = task_api
    default = client.get("/settings").json()
    assert default == {
        "auto_sync_minutes": 5, "deadline_reminders_enabled": True,
        "overdue_reminders_enabled": True, "appearance": "system",
    }
    changed = client.patch("/settings", json={
        "auto_sync_minutes": None, "deadline_reminders_enabled": False, "appearance": "dark",
    })
    assert changed.status_code == 200
    assert changed.json() == default | {
        "auto_sync_minutes": None, "deadline_reminders_enabled": False, "appearance": "dark",
    }
    assert client.get("/settings").json() == changed.json()
    assert client.patch("/settings", json={"appearance": "custom"}).status_code == 422
    assert client.patch("/settings", json={"overdue_reminders_enabled": "no"}).status_code == 422
    assert client.patch("/settings", json={"user_id": 3}).status_code == 422
    with database_context[0]() as session:
        from sqlalchemy import select

        other = session.scalar(select(User).where(User.ms_email == "other-task-api@example.invalid"))
        assert other.appearance == "system" and other.auto_sync_minutes == 5


def test_manual_sync_is_nonblocking_and_never_invents_a_timestamp(database_context, caplog):
    sessions, user_id = database_context
    account = "synthetic-sync@example.invalid"
    stamp = datetime(2026, 12, 14, 9)
    with sessions.begin() as session:
        user = session.get(User, user_id)
        user.ms_email = account
        user.auto_sync_minutes = None
        user.last_sync_at = stamp
    entered = Event()
    release = Event()
    calls = []

    def run(address, stop):
        calls.append(address)
        entered.set()
        assert release.wait(5)
        raise RuntimeError("Sensitive fake provider detail")

    application = create_app(
        sessions=sessions, account_reader=lambda: account, token_loader=lambda: _TOKEN,
        sync_factory=lambda: SyncCoordinator(run),
    )
    with _client(application, headers=_HEADERS) as client:
        assert client.get("/sync").json()["state"] == "idle"
        try:
            first = client.post("/sync")
            assert first.status_code == 202 and first.json()["state"] == "running"
            assert entered.wait(3)
            second = client.post("/sync")
            assert first.json()["job_id"] == second.json()["job_id"]
            assert client.get("/sync").json()["state"] == "running"
        finally:
            release.set()
        timeout = monotonic() + 4
        while monotonic() < timeout:
            result = client.get("/sync").json()
            if result["state"] != "running":
                break
            sleep(0.02)
        assert result["state"] == "failed"
        assert datetime.fromisoformat(result["last_synced_at"]) == stamp.replace(tzinfo=timezone.utc)
        assert calls == [account]
    assert "Sensitive fake provider detail" not in caplog.text


def test_partial_sync_reports_extraction_stage_and_ist_retry(monkeypatch):
    from app import sync_jobs

    def run(address, stop, *, report):
        report("outlook")
        report("extraction", True)
        report("reminders")
        return "partial"

    monkeypatch.setattr(sync_jobs, "sync_mailbox", run)
    coordinator = SyncCoordinator()
    try:
        coordinator._execute("synthetic@example.invalid", "job")
        status = coordinator._state.model_dump()
        assert status["state"] == "partial"
        assert status["failed_stage"] == "extraction"
        status["retry_not_before"] = "2026-12-16T20:00:00Z"
        assert sync_failure_message(status) == (
            "Sync did not finish during Gemini task extraction. Retry eligible from 17 Dec, 1:30 AM IST."
        )
    finally:
        coordinator.close()


def test_sync_scope_rejects_different_authenticated_account_before_persistence(monkeypatch):
    graph = Mock()
    graph.get_user_profile.return_value = {"mail": "other@example.invalid"}
    create_user = Mock()
    monkeypatch.setattr("app.user_service.UserService.get_or_create_user", create_user)
    with pytest.raises(RuntimeError, match="mailbox changed"):
        SyncService(graph).sync_inbox(expected_address="expected@example.invalid")
    create_user.assert_not_called()
    graph.get_initial_delta.assert_not_called()


def test_worker_token_lookup_is_noninteractive_and_mailbox_scoped():
    auth = MicrosoftAuth.__new__(MicrosoftAuth)
    auth.scopes = ["Mail.Read", "User.Read"]
    auth.allow_interactive = False
    auth.expected_address = "expected@example.invalid"
    auth.client = Mock()
    auth.client.get_accounts.return_value = [{"username": "other@example.invalid"}]
    with pytest.raises(RuntimeError, match="account changed"):
        auth.get_access_token()
    auth.client.acquire_token_silent_with_error.assert_not_called()
    auth.client.get_accounts.return_value = [{"username": "expected@example.invalid"}]
    auth.client.acquire_token_silent_with_error.return_value = None
    with pytest.raises(RuntimeError, match="sign-in is required"):
        auth.get_access_token()
    auth.client.initiate_device_flow.assert_not_called()
