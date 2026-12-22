"""Schedule mailbox work and in-app reminders from the backend lifecycle."""

from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
import logging
from threading import Event, Lock

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.api_dependencies import lookup_account
from app.calendar_sync import WAKE_SECONDS
from app.database_lease import LeaseLost, database_lease
from app.extraction_retry import RETRY_INTERVAL, ready_retries
from app.models import Task, TaskStatus
from app.real_email_gate import real_email_extraction_enabled
from app.reminder_service import RESET_HOUR, reconcile_reminders
from app.sync_jobs import SyncBusy
from app.task_timing import IST, ist_now, refresh_task_priority


_LOG = logging.getLogger(__name__)


class WorkScheduler:
    def __init__(self, sessions, account_reader, jobs, clock, *, enable_extraction=real_email_extraction_enabled,
                 calendar=None):
        self.sessions = sessions
        self.account_reader = account_reader
        self.jobs = jobs
        self.clock = clock
        self.enable_extraction = enable_extraction
        self.calendar = calendar
        self.scheduler = BackgroundScheduler(timezone=IST, job_defaults={"max_instances": 1, "coalesce": True})
        self._resources = ExitStack()
        self._lease_lock = Lock()
        self._closing = Event()
        self._lease = None
        self._engine = None
        self._schedule = None
        self._next_sync = None
        self._next_retry = None

    def start(self, engine) -> bool:
        self._engine = engine
        try:
            self._lease = self._resources.enter_context(database_lease(engine, "scheduler"))
        except SQLAlchemyError as error:
            _LOG.warning("Background scheduling unavailable (%s).", type(error).__name__)
            return False
        if not self._lease:
            self._resources.close()
            return False
        try:
            self.scheduler.add_job(self._safe_refresh, "cron", hour=RESET_HOUR, minute=0, id="reminders",
                                   misfire_grace_time=86400)
            self.scheduler.add_job(self._safe_refresh, "cron", hour=0, minute=0, id="rollover",
                                   misfire_grace_time=86400)
            self.scheduler.add_job(self._safe_tick, "interval", seconds=15, id="sync", misfire_grace_time=15)
            if self.calendar is not None:
                self._schedule_calendar_check()
            self._safe_refresh()
            self.scheduler.start()
        except Exception:
            self._resources.close()
            raise
        return True

    def _owns_schedule(self) -> bool:
        with self._lease_lock:
            if self._lease:
                try:
                    self._lease.require()
                    return True
                except LeaseLost:
                    pass
            self._resources.close()
            self._lease = self._resources.enter_context(database_lease(self._engine, "scheduler"))
            return bool(self._lease)

    def _safe_tick(self):
        try:
            if self._owns_schedule():
                self.tick()
        except SyncBusy:
            pass
        except Exception as error:
            _LOG.warning("Background sync check failed (%s).", type(error).__name__)

    def tick(self) -> None:
        instant = self.clock()
        address = self.account_reader()
        with self.sessions() as session:
            account = lookup_account(session, address) if address else None
            if account is None or account.auto_sync_minutes is None:
                self._schedule = self._next_sync = self._next_retry = None
                return
            schedule = account.id, address, account.auto_sync_minutes
            interval = timedelta(minutes=account.auto_sync_minutes)
            if schedule != self._schedule:
                self._schedule, self._next_retry = schedule, None
                last_sync = account.last_sync_at
                self._next_sync = (
                    max(instant, last_sync.replace(tzinfo=timezone.utc) + interval)
                    if last_sync else instant + interval
                )
            if self.jobs.snapshot(address).state in ("running", "reauth_required"):
                return
            retry = (
                self.enable_extraction() and (self._next_retry is None or instant >= self._next_retry)
                and ready_retries(session, account.id, instant)
            )
        periodic = self._next_sync is not None and instant >= self._next_sync
        if periodic or retry:
            self.jobs.start(address)
            self._next_sync = instant + interval
            if retry:
                self._next_retry = instant + RETRY_INTERVAL

    def _safe_refresh(self):
        try:
            if self._owns_schedule():
                self.refresh()
        except Exception as error:
            _LOG.warning("Background reminder check failed (%s).", type(error).__name__)

    def _safe_calendar(self):
        try:
            if not self._owns_schedule() or not (address := self.account_reader()):
                return
            with database_lease(self._engine, "calendar") as lease:
                if not lease:
                    return

                def guard():
                    lease.require()
                    if self._closing.is_set() or self.account_reader() != address:
                        raise LeaseLost("Calendar mailbox changed.")

                self.calendar.run(address, guard)
        except LeaseLost:
            pass
        except Exception as error:
            _LOG.warning("Background calendar check failed (%s).", type(error).__name__)

    def _schedule_calendar_check(self):
        self.scheduler.add_job(
            self._calendar_check, "date", id="calendar", replace_existing=True,
            run_date=datetime.now(timezone.utc) + timedelta(seconds=WAKE_SECONDS),
        )

    def _calendar_check(self):
        try:
            self._safe_calendar()
        finally:
            if not self._closing.is_set():
                self._schedule_calendar_check()

    def refresh(self):
        address = self.account_reader()
        if address is None:
            return
        instant = self.clock()
        today = ist_now(instant).date()
        with self.sessions.begin() as session:
            account = lookup_account(session, address)
            if account is None:
                return
            reconcile_reminders(session, account.id, instant)
            for task in session.scalars(select(Task).where(
                Task.user_id == account.id, Task.status == TaskStatus.PENDING, Task.priority_locked.is_(False),
            ).with_for_update()):
                refresh_task_priority(task, today)

    def close(self):
        self._closing.set()
        try:
            if self.scheduler.running:
                self.scheduler.shutdown()
        finally:
            self._resources.close()
