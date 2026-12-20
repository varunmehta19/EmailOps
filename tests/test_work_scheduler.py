"""Verify scheduler decisions with injected time and no external providers."""

from datetime import date, datetime, timedelta, timezone
from unittest.mock import Mock

from app.database import engine
from app.extraction_retry import provider_on_cooldown, ready_retries, retry_not_before
from app.models import Email, ProcessingLog, Task, User
from app.sync_jobs import SyncJobState
from app.work_scheduler import WorkScheduler
from test_personal_task_schema import task_context
from test_preprocessing_integration import database_context
from test_task_api import task_api


_NOW = datetime(2026, 12, 14, 3, 30, tzinfo=timezone.utc)
_ADDRESS = "scheduled@example.invalid"


def _set_user(sessions, user_id, **values):
    with sessions.begin() as session:
        account = session.get(User, user_id)
        account.ms_email = _ADDRESS
        for field, value in values.items():
            setattr(account, field, value)


def test_recurring_interval_off_and_account_changes(database_context):
    sessions, user_id = database_context
    _set_user(sessions, user_id, last_sync_at=_NOW.replace(tzinfo=None))
    instant = [_NOW]
    address = [_ADDRESS]
    jobs = Mock()
    jobs.snapshot.return_value = SyncJobState()
    manager = WorkScheduler(sessions, lambda: address[0], jobs, lambda: instant[0], enable_extraction=lambda: False)
    manager.tick()
    instant[0] = _NOW + timedelta(minutes=4)
    manager.tick()
    jobs.start.assert_not_called()
    instant[0] = _NOW + timedelta(minutes=5)
    manager.tick()
    jobs.start.assert_called_once_with(_ADDRESS)
    jobs.snapshot.return_value = SyncJobState(state="running", job_id="fixture")
    instant[0] = _NOW + timedelta(minutes=30)
    manager.tick()
    assert jobs.start.call_count == 1
    jobs.snapshot.return_value = SyncJobState()
    _set_user(sessions, user_id, auto_sync_minutes=None)
    manager.tick()
    assert jobs.start.call_count == 1
    _set_user(sessions, user_id, auto_sync_minutes=10, last_sync_at=instant[0].replace(tzinfo=None))
    manager.tick()
    address[0] = None
    instant[0] = _NOW + timedelta(hours=1)
    manager.tick()
    assert jobs.start.call_count == 1


def test_scheduler_restart_uses_interval_saved_by_settings_api(task_api, database_context):
    client, _ = task_api
    sessions, user_id = database_context
    with sessions.begin() as session:
        user = session.get(User, user_id)
        address = user.ms_email
        user.last_sync_at = _NOW.replace(tzinfo=None)
    assert client.patch("/settings", json={"auto_sync_minutes": 5}).json()["auto_sync_minutes"] == 5
    instant = [_NOW + timedelta(minutes=4, seconds=59)]
    jobs = Mock()
    jobs.snapshot.return_value = SyncJobState()
    restarted = WorkScheduler(sessions, lambda: address, jobs, lambda: instant[0], enable_extraction=lambda: False)
    restarted.tick()
    jobs.start.assert_not_called()
    instant[0] += timedelta(seconds=1)
    restarted.tick()
    jobs.start.assert_called_once_with(address)

    assert client.patch("/settings", json={"auto_sync_minutes": None}).json()["auto_sync_minutes"] is None
    restarted.tick()
    instant[0] += timedelta(hours=1)
    WorkScheduler(sessions, lambda: address, jobs, lambda: instant[0], enable_extraction=lambda: False).tick()
    jobs.start.assert_called_once_with(address)


def test_retry_floor_and_long_provider_cooldown(task_context):
    sessions, user_id, task_id = task_context
    _set_user(sessions, user_id, auto_sync_minutes=60, last_sync_at=_NOW.replace(tzinfo=None))
    with sessions.begin() as session:
        email = session.get(Email, session.get(Task, task_id).email_id)
        email.status, email.body_clean, email.classification_flags = "failed", "Synthetic task", []
        log = ProcessingLog(email_id=email.id, model="synthetic", status="temporary_failure",
                            created_at=_NOW.replace(tzinfo=None), retry_not_before=retry_not_before(_NOW, 1500))
        session.add(log)
    instant = [_NOW]
    jobs = Mock()
    jobs.snapshot.return_value = SyncJobState()
    manager = WorkScheduler(sessions, lambda: _ADDRESS, jobs, lambda: instant[0], enable_extraction=lambda: True)
    manager.tick()
    instant[0] = _NOW + timedelta(minutes=15)
    manager.tick()
    jobs.start.assert_not_called()
    with sessions() as session:
        assert provider_on_cooldown(session, user_id, instant[0])
    instant[0] = _NOW + timedelta(minutes=25)
    with sessions() as session:
        assert ready_retries(session, user_id, instant[0])
    manager.tick()
    manager.tick()
    jobs.start.assert_called_once_with(_ADDRESS)
    assert retry_not_before(_NOW, 0) == (_NOW + timedelta(minutes=15)).replace(tzinfo=None)


def test_refresh_recalculates_priority_and_startup_batch(task_context):
    sessions, user_id, task_id = task_context
    _set_user(sessions, user_id)
    with sessions.begin() as session:
        session.get(Task, task_id).due_date = date(2026, 12, 15)
    manager = WorkScheduler(sessions, lambda: _ADDRESS, Mock(), lambda: _NOW)
    manager.refresh()
    with sessions() as session:
        assert session.get(Task, task_id).priority == "high"
        assert session.get(User, user_id).notification_batch == date(2026, 12, 14)


def test_apscheduler_single_owner_and_clean_shutdown(database_context):
    sessions, _ = database_context
    active = WorkScheduler(sessions, lambda: None, Mock(), lambda: _NOW)
    duplicate = WorkScheduler(sessions, lambda: None, Mock(), lambda: _NOW)
    try:
        assert active.start(engine)
        assert not duplicate.start(engine)
        assert "hour='9'" in str(active.scheduler.get_job("reminders").trigger)
        assert "hour='0'" in str(active.scheduler.get_job("rollover").trigger)
        assert active.scheduler.get_job("reminders").misfire_grace_time == 86400
        assert active.scheduler.get_job("rollover").misfire_grace_time == 86400
    finally:
        duplicate.close()
        active.close()
    assert not active.scheduler.running
    try:
        assert duplicate.start(engine)
    finally:
        duplicate.close()
