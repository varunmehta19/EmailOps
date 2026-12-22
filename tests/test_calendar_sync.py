"""Synthetic Graph and disposable-MySQL tests for calendar reconciliation."""

from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.auth import OutlookReauthenticationRequired
from app.calendar_events import GRAPH_TIMEZONE, REMINDER_MINUTES, appointment_for
from app.calendar_graph import CalendarGraphError, UnsafeCalendarEvent
from app.calendar_sync import CalendarSync, settings_for
from app.email_service import EmailService
from app.local_account import SignInState
from app.models import CalendarEvent, CalendarSettings, Email, Task, User
from app.task_lifecycle import TaskAction, TaskEdits, apply_task_action, edit_task
from test_local_api import _HEADERS, _TOKEN, _client, create_app
from test_preprocessing_integration import database_context, make_message, persist_message


NOW = datetime(2026, 12, 20, 3, 29, tzinfo=timezone.utc)
DAY = date(2026, 12, 21)
LINK = "https://outlook.live.com/mail/0/deeplink/read/SyntheticItem"


class FakeCalendar:
    def __init__(self):
        self.events = {}
        self.calls = []
        self.submit = {}
        self.failure = None
        self.after_create = None
        self.after_delete = None
        self.hide = False

    def __enter__(self):
        return self

    def __exit__(self, *unused):
        pass

    def managed_events(self, prefix):
        self.calls.append(("list",))
        if self.failure:
            raise self.failure
        result = {}
        for key, event in self.events.items():
            if not self.hide and event.get("marker", "").startswith(prefix):
                result.setdefault(event["marker"], {})[key] = deepcopy(event)
        return result

    def create(self, transaction_id, marker, payload):
        self.calls.append(("create", transaction_id))
        if transaction_id in self.submit and self.submit[transaction_id] in self.events:
            return self.submit[transaction_id]
        key = "event-" + uuid4().hex
        self.events[key] = deepcopy(payload) | {"id": key, "marker": marker}
        self.submit[transaction_id] = key
        if self.after_create:
            self.after_create()
        return key

    def get(self, key, marker):
        if event := self.events.get(key):
            if event.get("marker") != marker:
                raise UnsafeCalendarEvent()
            return deepcopy(event)
        return None

    def update(self, event, marker, changes):
        self.calls.append(("update", event["id"]))
        self.events[event["id"]].update(deepcopy(changes))

    def delete(self, event, marker):
        if event.get("protected"):
            raise UnsafeCalendarEvent()
        self.calls.append(("delete", event["id"]))
        del self.events[event["id"]]
        if self.after_delete:
            self.after_delete()


@pytest.fixture
def calendar(database_context):
    sessions, user_id = database_context
    graph = FakeCalendar()
    instant = [NOW]
    persist_message(database_context, make_message(webLink=LINK))
    with sessions() as session:
        address = session.get(User, user_id).ms_email
        email_id = session.scalar(select(Email.id).where(Email.user_id == user_id))

    def add(**values):
        with sessions.begin() as session:
            task = Task(**({
                "user_id": user_id, "email_id": email_id, "owner": address,
                "title": "Submit the synthetic report", "notes": "Check the totals",
                "status": "pending", "source": "llm", "due_date": DAY, "dedupe_hash": uuid4().hex,
            } | values))
            session.add(task)
            session.flush()
            return task.id

    def run():
        CalendarSync(sessions, lambda: instant[0], lambda mailbox: graph).run(address, lambda: None)

    def enable(value):
        with sessions.begin() as session:
            settings_for(session, user_id, lock=True).enabled = value

    def record(task_id):
        with sessions() as session:
            return session.get(CalendarEvent, (user_id, task_id))

    def action(task_id, transition):
        with sessions.begin() as session:
            apply_task_action(session, user_id, task_id, transition, now=instant[0])

    def edit(task_id, **values):
        with sessions.begin() as session:
            edit_task(session, user_id, task_id, TaskEdits(**values), now=instant[0])

    return SimpleNamespace(sessions=sessions, user_id=user_id, email_id=email_id, address=address,
                           graph=graph, add=add, run=run, enable=enable, instant=instant,
                           record=record, action=action, edit=edit)


def test_eligibility_payload_multiple_tasks_and_no_rewrites(calendar):
    first = calendar.add(priority="low", priority_locked=True)
    second = calendar.add(title="Another task from the same message", priority="normal", priority_locked=True)
    excluded = [
        calendar.add(owner="other@example.invalid"),
        calendar.add(needs_review=True), calendar.add(owner=None),
        calendar.add(status="done"), calendar.add(status="dismissed"),
        calendar.add(due_date=None), calendar.add(deadline_unclear=True),
        calendar.add(deadline_alternatives=[DAY.isoformat(), "2026-12-22"]),
    ]
    calendar.run()
    events = calendar.graph.events
    assert len(events) == 2
    assert all(calendar.record(key) is None for key in excluded)
    a, b = (events[calendar.record(key).event_id] for key in (first, second))
    assert a["subject"] == "Submit the synthetic report"
    assert b["subject"] == "Another task from the same message"
    assert a["start"] == {"dateTime": "2026-12-21T00:00:00", "timeZone": GRAPH_TIMEZONE}
    assert a["end"]["dateTime"] == "2026-12-22T00:00:00"
    assert a["isAllDay"] is True and a["showAs"] == "free"
    assert a["isReminderOn"] is True and a["reminderMinutesBeforeStart"] == 900
    assert set(a) == {"id", "marker", "subject", "body", "start", "end",
                      "isAllDay", "showAs", "isReminderOn", "reminderMinutesBeforeStart"}
    content = a["body"]["content"]
    for fragment in (LINK, "Check the totals", "Priority: Low", "Status: Pending", "Deadline: 2026-12-21",
                     "Synthetic Integration User", "Project report", "Synthetic Sender"):
        assert fragment in content
    assert "Submit the report by Friday" not in content
    calendar.run()
    assert [call[0] for call in calendar.graph.calls] == ["list", "create", "create", "list"]


def test_calendar_invitations_skipped_and_unsafe_links_omitted(calendar):
    with calendar.sessions.begin() as session:
        email = session.get(Email, calendar.email_id)
        email.graph_message_type = "#microsoft.graph.eventMessageRequest"
    task = calendar.add()
    calendar.run()
    assert calendar.graph.events == {}
    assert calendar.record(task) is None
    with calendar.sessions.begin() as session:
        email = session.get(Email, calendar.email_id)
        email.graph_message_type = None
        email.web_link = "https://not-outlook.example.invalid/private"
        email.status = "skipped"
    calendar.run()
    assert calendar.graph.events == {}
    with calendar.sessions.begin() as session:
        session.get(Email, calendar.email_id).status = "processed"
    calendar.run()
    event = calendar.graph.events[calendar.record(task).event_id]
    assert "Original Outlook email" not in event["body"]["content"]


def test_reminder_cutoff_overdue_and_date_rollover(calendar):
    key = calendar.add(due_date=date(2026, 12, 21))
    with calendar.sessions() as session:
        task = session.get(Task, key)
        user = session.get(User, calendar.user_id)
        outlook = appointment_for(task, user, NOW.date())
        assert outlook.reminder_is_future(NOW)
        assert not outlook.reminder_is_future(NOW + timedelta(minutes=1))
        assert REMINDER_MINUTES == 15 * 60
    calendar.instant[0] = NOW + timedelta(minutes=1)
    calendar.run()
    primary = calendar.record(key).event_id
    assert calendar.graph.events[primary]["isReminderOn"] is False
    calendar.edit(key, deadlines=["2026-12-31"])
    calendar.run()
    event = calendar.graph.events[primary]
    assert event["end"]["dateTime"] == "2027-01-01T00:00:00"
    assert event["isReminderOn"] is True
    calendar.edit(key, deadlines=["2026-12-20"])
    calendar.run()
    assert event["isReminderOn"] is False
    calendar.instant[0] += timedelta(days=2)
    calendar.run()
    assert calendar.record(key).event_id == primary
    assert event["start"]["dateTime"] == "2026-12-20T00:00:00"


@pytest.mark.parametrize("transition, restore", [
    (TaskAction.DONE, TaskAction.REOPEN),
    (TaskAction.DISCARD, TaskAction.RESTORE),
    (TaskAction.REVIEW, TaskAction.CONFIRM),
])
def test_lifecycle_uses_real_task_actions(calendar, transition, restore):
    key = calendar.add()
    calendar.run()
    first = calendar.record(key).event_id
    calendar.action(key, transition)
    calendar.run()
    assert first not in calendar.graph.events and calendar.record(key) is None
    calendar.action(key, restore)
    calendar.run()
    second = calendar.record(key).event_id
    assert second != first
    calendar.edit(key, deadlines=[])
    calendar.run()
    assert second not in calendar.graph.events and calendar.record(key) is None


def test_source_email_deletion_persists_cleanup_across_runs(calendar):
    keys = [calendar.add(), calendar.add(title="Another independent task")]
    calendar.run()
    primary = {calendar.record(key).event_id for key in keys}
    calendar.graph.events["unrelated"] = {"id": "unrelated", "subject": "Submit the synthetic report"}
    with calendar.sessions.begin() as session:
        EmailService.delete_locked_email(session, session.get(Email, calendar.email_id))
    calendar.graph.failure = CalendarGraphError(429, delay=600)
    calendar.run()
    assert all(calendar.record(key) is not None for key in keys)
    assert primary <= calendar.graph.events.keys()
    calendar.instant[0] += timedelta(minutes=9)
    call_count = len(calendar.graph.calls)
    calendar.run()
    assert len(calendar.graph.calls) == call_count
    calendar.graph.failure = None
    calendar.instant[0] += timedelta(minutes=1)
    calendar.run()
    assert set(calendar.graph.events) == {"unrelated"}
    assert all(calendar.record(key) is None for key in keys)


def test_external_changes_repaired_duplicates_removed_and_missing_event_recreated(calendar):
    key = calendar.add()
    calendar.run()
    primary = calendar.record(key).event_id
    event = calendar.graph.events[primary]
    calendar.graph.events["duplicate"] = deepcopy(event) | {"id": "duplicate"}
    calendar.graph.events["unrelated"] = {"id": "unrelated", "subject": event["subject"]}
    event.update(subject="Changed outside EmailOps", showAs="busy", body={"contentType": "text", "content": "Other"},
                 isReminderOn=False, reminderMinutesBeforeStart=10)
    event["start"]["dateTime"] = "2026-12-22T00:00:00"
    calendar.edit(key, title="Current task title", deadlines=["2026-12-24"], priority="low")
    calendar.run()
    assert set(calendar.graph.events) == {primary, "unrelated"}
    assert event["subject"] == "Current task title" and event["showAs"] == "free"
    assert event["start"]["dateTime"] == "2026-12-24T00:00:00" and event["isReminderOn"] is True
    assert "Priority: Low" in event["body"]["content"]
    del calendar.graph.events[primary]
    calendar.instant[0] += timedelta(minutes=2)
    calendar.run()
    assert calendar.record(key).event_id not in {primary, "duplicate", "unrelated"}
    calendar.action(key, TaskAction.DONE)
    calendar.run()
    assert set(calendar.graph.events) == {"unrelated"}


def test_lost_create_response_recovers_by_marker_and_uses_same_retry_identity(calendar):
    key = calendar.add()

    def lost():
        raise CalendarGraphError()

    calendar.graph.after_create = lost
    calendar.run()
    assert calendar.record(key).event_id is None
    assert len(calendar.graph.events) == 1
    calendar.instant[0] += timedelta(minutes=2)
    calendar.graph.after_create = None
    calendar.graph.hide = True
    calendar.run()
    calendar.graph.hide = False
    calendar.run()
    assert calendar.record(key).event_id in calendar.graph.events
    creates = [row[1] for row in calendar.graph.calls if row[0] == "create"]
    assert len(creates) == 2 and creates[0] == creates[1]
    assert len(calendar.graph.events) == 1


def test_ambiguous_absence_waits_for_confirmation_and_disable_cleanup(calendar):
    key = calendar.add()
    create = calendar.graph.create
    calendar.graph.create = Mock(side_effect=CalendarGraphError())
    calendar.run()
    assert calendar.record(key).create_attempted_at is not None
    calendar.enable(False)
    calendar.instant[0] += timedelta(minutes=10)
    calendar.run()
    assert calendar.record(key).absence_observed_at is not None
    calendar.instant[0] += timedelta(minutes=2)
    calendar.run()
    assert calendar.record(key) is None and calendar.graph.events == {}
    calendar.graph.create = create
    calendar.enable(True)
    calendar.run()
    assert len(calendar.graph.events) == 1


def test_latest_state_after_inflight_create_and_cleanup(calendar):
    key = calendar.add()
    calendar.graph.after_create = lambda: calendar.action(key, TaskAction.DONE)
    calendar.run()
    assert calendar.graph.events == {} and calendar.record(key) is None
    calendar.graph.after_create = lambda: calendar.edit(key, deadlines=["2026-12-28"])
    calendar.action(key, TaskAction.REOPEN)
    calendar.run()
    event_id = calendar.record(key).event_id
    assert calendar.graph.events[event_id]["start"]["dateTime"] == "2026-12-28T00:00:00"
    calendar.graph.after_create = None
    calendar.graph.after_delete = lambda: calendar.enable(True)
    calendar.enable(False)
    calendar.run()
    assert len(calendar.graph.events) == 1
    assert calendar.record(key).event_id != event_id


def test_lost_delete_response_retries_without_recreating_ineligible_event(calendar):
    key = calendar.add()
    calendar.run()
    primary = calendar.record(key).event_id
    calendar.action(key, TaskAction.DISCARD)

    def lost():
        raise CalendarGraphError(503)

    calendar.graph.after_delete = lost
    calendar.run()
    assert primary not in calendar.graph.events and calendar.record(key).failed
    calendar.instant[0] += timedelta(minutes=2)
    calendar.graph.after_delete = None
    calendar.run()
    assert calendar.graph.events == {} and calendar.record(key) is None


def test_stale_update_converges_to_newest_deadline_in_same_pass(calendar):
    key = calendar.add()
    calendar.run()
    primary = calendar.record(key).event_id
    update = calendar.graph.update

    def first_patch(event, marker, changes):
        update(event, marker, changes)
        calendar.edit(key, deadlines=["2027-01-02"])
        calendar.graph.update = update

    calendar.edit(key, deadlines=["2026-12-28"])
    calendar.graph.update = first_patch
    calendar.run()
    assert calendar.record(key).event_id == primary
    assert calendar.graph.events[primary]["start"]["dateTime"] == "2027-01-02T00:00:00"


def test_unknown_or_converted_events_fail_closed_and_cleanup_is_reported(calendar):
    key = calendar.add()
    calendar.run()
    primary = calendar.record(key).event_id
    calendar.graph.events[primary]["protected"] = True
    calendar.enable(False)
    calendar.run()
    assert calendar.record(key).failed and primary in calendar.graph.events
    application = create_app(
        sessions=calendar.sessions, account_reader=lambda: calendar.address, token_loader=lambda: _TOKEN,
    )
    with _client(application, headers=_HEADERS) as client:
        assert client.get("/calendar").json()["cleanup"] == "incomplete"
    calendar.graph.events[primary].pop("protected")
    calendar.instant[0] += timedelta(minutes=10)
    calendar.run()
    assert calendar.record(key) is None


def test_settings_auth_recovery_indicators_and_reminder_preferences(calendar):
    key = calendar.add()
    consent = Mock()
    consent.start.return_value = consent.snapshot.return_value = SignInState(state="complete")
    application = create_app(
        sessions=calendar.sessions, account_reader=lambda: calendar.address, token_loader=lambda: _TOKEN,
        clock=lambda: calendar.instant[0], calendar_sign_in_factory=lambda: consent,
    )
    with _client(application, headers=_HEADERS) as client:
        original = client.get("/settings").json()
        assert client.get("/calendar").json() == {
            "enabled": False, "connection": "authorization_required", "cleanup": "none",
        }
        assert client.patch("/calendar", json={"enabled": False}).status_code == 409
        assert client.patch("/calendar", json={"enabled": "false"}).status_code == 422
        calendar.graph.failure = OutlookReauthenticationRequired()
        calendar.run()
        assert client.get("/calendar").json()["connection"] == "authorization_required"
        assert client.post("/calendar/authorize").status_code == 202
        assert client.get("/calendar/authorize").json()["state"] == "complete"
        calendar.graph.failure = None
        calendar.run()
        assert client.get("/calendar").json()["enabled"] is True
        task, = client.get("/tasks").json()["items"]
        assert task["id"] == key and task["calendar_state"] == "synced"
        assert client.patch(f"/tasks/{key}", json={"title": "Renamed"}).status_code == 200
        assert client.get("/tasks").json()["items"][0]["calendar_state"] == "pending"
        calendar.graph.failure = OutlookReauthenticationRequired()
        calendar.run()
        assert client.get("/tasks").json()["items"][0]["calendar_state"] == "unsuccessful"
        assert client.patch("/calendar", json={"enabled": False, "confirm_removal": True}).json()["cleanup"] == "incomplete"
        assert client.get("/settings").json() == original
        consent.start.assert_called_once()
    with calendar.sessions() as session:
        assert session.get(CalendarSettings, calendar.user_id).enabled is False


def test_account_outage_does_not_mark_unchanged_synced_events_as_failed(calendar):
    keys = (calendar.add(), calendar.add(title="Other scheduled task"))
    calendar.run()
    event_ids = {calendar.record(key).event_id for key in keys}
    application = create_app(
        sessions=calendar.sessions, account_reader=lambda: calendar.address, token_loader=lambda: _TOKEN,
        clock=lambda: calendar.instant[0],
    )
    with _client(application, headers=_HEADERS) as client:
        before = client.get("/sync").json()["calendar_revision"]
        calendar.graph.failure = CalendarGraphError(503)
        calendar.run()
        unavailable = client.get("/sync").json()["calendar_revision"]
        assert unavailable != before
        assert client.get("/calendar").json()["connection"] == "unavailable"
        assert {row["calendar_state"] for row in client.get("/tasks").json()["items"]} == {"synced"}
        calendar.edit(keys[0], title="An unsynced task change")
        assert {row["id"]: row["calendar_state"] for row in client.get("/tasks").json()["items"]} == {
            keys[0]: "unsuccessful", keys[1]: "synced",
        }
        calendar.graph.failure = None
        calendar.instant[0] += timedelta(minutes=2)
        calendar.run()
        assert client.get("/sync").json()["calendar_revision"] != unavailable
        assert {row["calendar_state"] for row in client.get("/tasks").json()["items"]} == {"synced"}
    assert set(calendar.graph.events) == event_ids
