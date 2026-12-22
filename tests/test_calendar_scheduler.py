"""Verify Calendar scheduling is independent and uses a cross-process lease."""

from datetime import datetime, timezone
from unittest.mock import Mock

from app.database import engine
from app.work_scheduler import WorkScheduler


def test_calendar_lease_skips_overlapping_workers():
    clock = lambda: datetime.now(timezone.utc)
    address = "scheduler@example.invalid"
    other = Mock()
    second = WorkScheduler(Mock(), lambda: address, Mock(), clock, calendar=other)
    first = WorkScheduler(Mock(), lambda: address, Mock(), clock, calendar=Mock())
    for manager in (first, second):
        manager._engine = engine
        manager._owns_schedule = lambda: True

    def work(mailbox, guard):
        assert mailbox == address
        guard()
        second._safe_calendar()
        other.run.assert_not_called()

    first.calendar.run.side_effect = work
    try:
        first._safe_calendar()
        first.calendar.run.assert_called_once()
        second._safe_calendar()
        other.run.assert_called_once()
    finally:
        first.close()
        second.close()


def test_next_local_check_is_queued_only_after_current_work_finishes():
    manager = WorkScheduler(Mock(), lambda: None, Mock(), lambda: datetime.now(timezone.utc))
    manager.scheduler = Mock()
    manager._schedule_calendar_check()
    callback, trigger = manager.scheduler.add_job.call_args.args
    assert trigger == "date"

    def work():
        assert manager.scheduler.add_job.call_count == 1

    manager._safe_calendar = Mock(side_effect=work)
    callback()
    assert manager.scheduler.add_job.call_count == 2
    manager._closing.set()
    manager._safe_calendar.side_effect = None
    callback()
    assert manager.scheduler.add_job.call_count == 2
