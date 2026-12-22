"""Reconcile Outlook appointments from current task state without locking task writes."""

from datetime import timedelta, timezone
from uuid import uuid4

from sqlalchemy import or_, select
from sqlalchemy.dialects.mysql import insert
from sqlalchemy.orm import joinedload

from app.auth import OutlookReauthenticationRequired
from app.calendar_events import appointment_changes, appointment_for
from app.calendar_graph import CalendarGraph, CalendarGraphError, UnsafeCalendarEvent
from app.models import CalendarEvent, CalendarSettings, Task, TaskStatus, User
from app.task_timing import ist_now


INTERVAL_SECONDS = 120
WAKE_SECONDS = 3
_VERIFY_ABSENCE = timedelta(minutes=10)
_TASK_RETRY = timedelta(minutes=10)
_AUTH_RETRY = timedelta(minutes=10)


class DesiredCalendarStateChanged(RuntimeError):
    """A local edit superseded a previously read appointment."""


def settings_for(session, user_id: int, *, lock=False) -> CalendarSettings:
    current = session.get(CalendarSettings, user_id, with_for_update=lock)
    if current is None:
        statement = insert(CalendarSettings).values(user_id=user_id)
        session.execute(statement.on_duplicate_key_update(user_id=user_id))
        current = session.get(CalendarSettings, user_id, with_for_update=lock)
    return current


def _utc_now(instant):
    return instant.astimezone(timezone.utc).replace(tzinfo=None)


class CalendarSync:
    def __init__(self, sessions, clock, graph_factory=CalendarGraph, *, scheduled=False):
        self.sessions = sessions
        self.clock = clock
        self.graph_factory = graph_factory
        self.scheduled = scheduled
        self._last_scan = None
        self.active_task: tuple[int, int] | None = None

    def run(self, address: str, guard) -> None:
        now = _utc_now(self.clock())
        with self.sessions.begin() as session:
            user_id = session.scalar(select(User.id).where(User.ms_email == address))
            if user_id is None:
                return
            settings = settings_for(session, user_id)
            if settings.retry_at and now < settings.retry_at:
                return
            key = (user_id, settings.change_version)
            if self.scheduled and self._last_scan:
                previous, previous_at = self._last_scan
                if key == previous and now < previous_at + timedelta(seconds=INTERVAL_SECONDS):
                    return
            if settings.enabled is False and session.scalar(
                select(CalendarEvent.task_id).where(CalendarEvent.user_id == user_id).limit(1)
            ) is None:
                return
            prefix = settings.namespace + ":"
            self._last_scan = (key, now)
        try:
            with self.graph_factory(address) as graph:
                guard()
                remote = graph.managed_events(prefix)
                guard()
                self._connection(user_id, "connected")
                for task_id in self._task_ids(user_id):
                    self.active_task = (user_id, task_id)
                    try:
                        self._reconcile_current(graph, guard, user_id, task_id, prefix, remote)
                    finally:
                        self.active_task = None
                guard()
                self._connection(user_id, "connected", reset=True)
        except OutlookReauthenticationRequired:
            guard()
            self._connection(user_id, "authorization_required", minimum_delay=_AUTH_RETRY)
        except CalendarGraphError as error:
            guard()
            self._connection(user_id, "unavailable", minimum_delay=timedelta(seconds=error.delay))

    def _connection(self, user_id, state, *, minimum_delay=None, reset=False):
        with self.sessions.begin() as session:
            row = session.get(CalendarSettings, user_id, with_for_update=True)
            row.connection = state
            if state == "connected" and row.enabled is None:
                row.enabled = True
            if reset:
                row.failures, row.retry_at = 0, None
                row.last_synced_at = _utc_now(self.clock())
            elif minimum_delay is not None:
                row.failures = min(row.failures + 1, 4)
                delay = max(minimum_delay, timedelta(minutes=min(15, 2 ** row.failures)))
                row.retry_at = _utc_now(self.clock()) + delay

    def _task_ids(self, user_id):
        with self.sessions() as session:
            settings = session.get(CalendarSettings, user_id)
            tracked = set(session.scalars(select(CalendarEvent.task_id).where(CalendarEvent.user_id == user_id)))
            if settings.enabled:
                tracked.update(session.scalars(select(Task.id).where(
                    Task.user_id == user_id, Task.status == TaskStatus.PENDING,
                    Task.needs_review.is_(False), Task.deadline_unclear.is_(False),
                    or_(Task.due_date.is_not(None), Task.deadline_alternatives.is_not(None)),
                )))
            return sorted(tracked)

    def _desired(self, user_id, task_id):
        with self.sessions() as session:
            if not session.get(CalendarSettings, user_id).enabled:
                return None
            task = session.scalar(select(Task).where(
                Task.user_id == user_id, Task.id == task_id,
            ).options(joinedload(Task.email)))
            if task is not None:
                return appointment_for(task, session.get(User, user_id), ist_now(self.clock()).date())
            return None

    def _reconcile_current(self, graph, guard, user_id, task_id, prefix, remote):
        for _ in range(3):
            desired = self._desired(user_id, task_id)

            def check_current():
                guard()
                if self._desired(user_id, task_id) != desired:
                    raise DesiredCalendarStateChanged()

            try:
                self._reconcile_task(graph, check_current, guard, user_id, task_id, prefix, remote, desired)
            except DesiredCalendarStateChanged:
                pass
            except CalendarGraphError as error:
                guard()
                permanent = isinstance(error, UnsafeCalendarEvent) or error.status in {400, 404, 405, 422}
                self._save(user_id, task_id, failed=True,
                           retry_at=_utc_now(self.clock()) + _TASK_RETRY if permanent else None)
                if not permanent:
                    raise
                return
            else:
                if self._desired(user_id, task_id) == desired:
                    return
            guard()
            remote = graph.managed_events(prefix)

    def _save(self, user_id, task_id, **changes):
        with self.sessions.begin() as session:
            row = session.get(CalendarEvent, (user_id, task_id))
            if row is not None:
                for field, value in changes.items():
                    setattr(row, field, value)

    def _forget(self, user_id, task_id):
        with self.sessions.begin() as session:
            if row := session.get(CalendarEvent, (user_id, task_id)):
                session.delete(row)

    def _reconcile_task(self, graph, check_current, guard, user_id, task_id, prefix, remote, desired):
        now = _utc_now(self.clock())
        with self.sessions.begin() as session:
            row = session.get(CalendarEvent, (user_id, task_id))
            if row is None:
                if desired is None:
                    return
                row = CalendarEvent(user_id=user_id, task_id=task_id)
                session.add(row)
                session.flush()
        if row.retry_at and now < row.retry_at:
            return
        marker = prefix + row.transaction_id
        events = dict(remote.get(marker, {}))
        if row.event_id and row.event_id not in events:
            if event := graph.get(row.event_id, marker):
                events[row.event_id] = event
        if desired is None:
            self._remove(graph, check_current, guard, row, marker, events, now)
        elif events:
            self._repair(graph, check_current, guard, row, marker, events, desired)
        else:
            self._create(graph, check_current, guard, row, prefix, now, desired)

    def _remove(self, graph, check_current, guard, row, marker, events, now):
        # A request lost after POST can become visible on a subsequent scan.
        if not events and not row.event_id and row.create_attempted_at:
            if row.absence_observed_at is None:
                self._save(row.user_id, row.task_id, absence_observed_at=now)
                return
            if now < max(row.absence_observed_at + timedelta(seconds=INTERVAL_SECONDS),
                         row.create_attempted_at + _VERIFY_ABSENCE):
                return
        for primary_id in sorted(events):
            if event := graph.get(primary_id, marker):
                check_current()
                graph.delete(event, marker)
                guard()
        guard()
        self._forget(row.user_id, row.task_id)

    def _repair(self, graph, check_current, guard, row, marker, events, desired):
        primary = row.event_id if row.event_id in events else min(events)
        for duplicate in sorted(events.keys() - {primary}):
            if event := graph.get(duplicate, marker):
                check_current()
                graph.delete(event, marker)
                guard()
        instant = self.clock()
        if appointment_changes(events[primary], desired, instant):
            event = graph.get(primary, marker)
            if event is None:
                return
            check_current()
            if changes := appointment_changes(event, desired, self.clock()):
                graph.update(event, marker, changes)
                guard()
        self._save(row.user_id, row.task_id, event_id=primary, applied=desired.fingerprint,
                   absence_observed_at=None, failed=False, retry_at=None)

    def _create(self, graph, check_current, guard, row, prefix, now, desired):
        check_current()
        if row.event_id:
            if row.create_attempted_at and now < row.create_attempted_at + timedelta(seconds=INTERVAL_SECONDS):
                return
            # A known event is gone. Use a new creation identity for its replacement.
            row.transaction_id = str(uuid4())
            self._save(row.user_id, row.task_id, transaction_id=row.transaction_id, event_id=None, applied=None)
        self._save(row.user_id, row.task_id, create_attempted_at=now, absence_observed_at=None)
        check_current()
        primary = graph.create(row.transaction_id, prefix + row.transaction_id, desired.payload(self.clock()))
        guard()
        self._save(row.user_id, row.task_id, event_id=primary, applied=desired.fingerprint,
                   failed=False, retry_at=None)
