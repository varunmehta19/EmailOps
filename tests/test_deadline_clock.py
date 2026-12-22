"""Exercise grounded optional times and the calendar/task lifecycle."""

import json
from datetime import date, datetime, time, timedelta, timezone

import pytest

from app.calendar_events import REMINDER_MINUTES
from app.calendar_sync import CalendarSync, settings_for
from app.extraction_schemas import TaskExtractionResult
from app.extraction_validation import validate_extraction
from app.email_service import EmailService
from app.models import Email, Task
from app.reminder_service import reconcile_reminders
from app.task_lifecycle import InvalidTaskTransition
from app.task_lifecycle import TaskEdits, edit_task
from app.task_queries import TaskFilters, select_tasks
from app.task_timing import DeadlineStatus, IST, classify_task
from test_calendar_sync import calendar
from test_preprocessing_integration import database_context


def extracted(phrase, evidence=None, receipt="2026-12-21T10:30:00+00:00"):
    stamp = datetime.fromisoformat(receipt)
    context = {
        "received_at_utc": stamp.isoformat(), "received_at_local": stamp.astimezone(IST).isoformat(),
        "timezone": "Asia/Kolkata", "to": ["lee@example.invalid"], "subject": "Practice",
        "body": f"Lee, please submit the sample report {phrase}.",
    }
    raw = TaskExtractionResult.model_validate_json(json.dumps({"tasks": [{
        "title": "Submit the sample report", "owner": "Lee", "due_date": None,
        "priority": "normal", "requires_review": False,
        "evidence": {"task": "submit the sample report", "owner": "Lee", "deadline": evidence, "priority": None},
    }]}))
    return validate_extraction(raw, json.dumps(context)).tasks[0]


@pytest.mark.parametrize("phrase,evidence,day,clock", [
    ("today", "today", 21, None),
    ("tomorrow", "tomorrow", 22, None),
    ("by tomorrow 5 PM", "tomorrow", 22, time(17)),
    ("today at 5 PM", "today at 5 PM", 21, time(17)),
    ("today at 17:05:20", None, 21, time(17, 5, 20)),
    ("within two hours", None, 21, time(18)),
    ("within 30 minutes", "within 30 minutes", 21, time(16, 30)),
    ("within 24 hours", None, 22, time(16)),
    ("ASAP", None, 21, None),
    ("without delay", None, 21, None),
    ("ASAP, by tomorrow", "ASAP", 22, None),
    ("EOD", None, 21, None),
    ("by EOD today", "today", 21, None),
    ("by end of day tomorrow", "end of day", 22, None),
    ("EOD Friday", "EOD Friday", 25, None),
    ("EOD on Friday", "EOD", 25, None),
    ("Friday by EOD", "EOD", 25, None),
    ("by close of business", "close of business", 21, None),
    ("by EOB tomorrow", "EOB", 22, None),
    ("tonight", "tonight", 21, None),
    ("tonight at 7 PM", "tonight", 21, time(19)),
    ("COB tomorrow 6 PM", "COB tomorrow 6 PM", 22, time(18)),
    ("tomorrow at 5 p.m. UTC", "tomorrow", 22, time(22, 30)),
    ("today at 11 PM America/New_York", None, 22, time(9, 30)),
    ("at 5 PM UTC+02:00 on 2026-12-22", None, 22, time(20, 30)),
    ("soon", "soon", None, None),
    ("at your earliest convenience", "at your earliest convenience", None, None),
    ("whenever possible", "whenever possible", None, None),
    ("when you get a chance", "when you get a chance", None, None),
    ("at your convenience", "at your convenience", None, None),
    ("when you have time", "when you have time", None, None),
    ("when you get a chance, by Friday", "when you get a chance", 25, None),
    ("", None, None, None),
])
def test_grounded_date_time_and_flexible_language(phrase, evidence, day, clock):
    task = extracted(phrase, evidence)
    assert task.due_date == (date(2026, 12, day) if day else None)
    assert task.assessment.due_time == clock
    assert not task.requires_review


def test_interval_uses_original_receipt_and_rolls_over_at_midnight():
    task = extracted("within two hours", receipt="2026-12-21T17:30:18+00:00")
    assert task.due_date == date(2026, 12, 22)
    assert task.assessment.due_time == time(1, 0, 18)


@pytest.mark.parametrize("expression", [
    "{day} at 5 PM", "{day}, 5 PM", "{day} 5 PM", "{day} by 5 PM",
    "By 5 PM {day}", "{day} at 5:00 PM", "{day} at 17:00",
])
@pytest.mark.parametrize("wording,day", [("Tomorrow", 22), ("Today", 21), ("22 December 2026", 22)])
def test_natural_date_and_clock_connectors(wording, day, expression):
    phrase = expression.format(day=wording)
    task = extracted(phrase, phrase)
    assert task.due_date == date(2026, 12, day)
    assert task.assessment.due_time == time(17)
    assert not task.requires_review


@pytest.mark.parametrize("phrase,clock", [
    ("Today without fail", None), ("Today positively", None),
    ("Positively by today", None), ("By today without fail", None),
    ("Today without fail by 5 PM", time(17)), ("Today positively by 5 PM", time(17)),
])
def test_emphasis_retains_explicit_deadline_without_inventing_a_clock(phrase, clock):
    for evidence in (None, phrase, "Today" if "Today" in phrase else "today"):
        task = extracted(phrase, evidence)
        assert task.due_date == date(2026, 12, 21)
        assert task.assessment.due_time == clock
        assert task.priority == "high" and not task.requires_review


@pytest.mark.parametrize("phrase", ["today at 5", "tomorrow 5 PM CST", "tomorrow at 5 PM or 6 PM"])
def test_ambiguous_time_is_left_for_review(phrase):
    task = extracted(phrase, phrase)
    assert task.due_date is None and task.assessment.due_time is None
    assert task.requires_review and task.assessment.deadline_unclear


@pytest.mark.parametrize("wording,clock", [
    ("29th December", None), ("29 Dec", None), ("29 Dec 2026", None),
    ("29 Dec 26", None), ("29th Dec 2026", None), ("December 29, 2026", None),
    ("Dec 29, 26", None), ("29th December, 4:00 PM", time(16)),
    ("29 Dec 26 at 4 PM", time(16)), ("4 PM on 29th Dec", time(16)),
    ("decEMBER 29th,26,16:00", time(16)), ("29th   DECEMBER  ,  4:00 PM", time(16)),
    ("29 December 16:00", time(16)), ("29th Dec, 26, 4 PM", time(16)),
    ("29th Dec. at 4 PM", time(16)), ("Dec. 29, 26", None),
])
@pytest.mark.parametrize("cite", [True, False])
def test_written_date_and_optional_clock(wording, clock, cite):
    phrase = f"by {wording}"
    task = extracted(phrase, wording if cite else None)
    assert task.due_date == date(2026, 12, 29)
    assert task.assessment.due_time == clock
    assert not task.requires_review


@pytest.mark.parametrize("month,full,short", [
    (1, "January", "Jan"), (2, "February", "Feb"), (3, "March", "Mar"),
    (4, "April", "Apr"), (5, "May", "May"), (6, "June", "Jun"),
    (7, "July", "Jul"), (8, "August", "Aug"), (9, "September", "Sep"),
    (9, "September", "Sept"), (10, "October", "Oct"), (11, "November", "Nov"),
    (12, "December", "Dec"),
])
def test_month_names_use_the_same_date_grammar(month, full, short):
    for wording, day, clock in (
        (f"1st {full.upper()}", 1, None),
        (f"{short.lower()} 2nd, 26 at 4 PM", 2, time(16)),
        (f"4 PM on 3rd {short} 2026", 3, time(16)),
        (f"4th {full.swapcase()}, 16:00", 4, time(16)),
    ):
        task = extracted(f"by {wording}", wording, receipt="2026-01-01T00:00:00+00:00")
        assert task.due_date == date(2026, month, day)
        assert task.assessment.due_time == clock
        assert not task.requires_review


@pytest.mark.parametrize("wording,expected", [
    ("29th Feb 28", date(2028, 2, 29)),
    ("29th Feb 26", None), ("31st Sept 26", None), ("12nd Jan 27", None),
    ("1st Jan", None), ("1st Jan 27", date(2027, 1, 1)),
    ("Friday, 29th December 2026", None), ("Tuesday, 29th December 2026", date(2026, 12, 29)),
])
def test_written_dates_respect_calendar_and_year_ambiguity(wording, expected):
    task = extracted(f"by {wording}", wording)
    assert task.due_date == expected
    assert task.assessment.due_time is None
    assert task.assessment.deadline_unclear is (expected is None)
    assert task.requires_review is (expected is None)


def test_reported_sentence_resolves_date_and_clock_from_partial_citation():
    task = extracted("by 29th December, 4:00 PM", "29th December")
    assert task.due_date == date(2026, 12, 29)
    assert task.assessment.due_time == time(16)
    assert not task.requires_review


@pytest.mark.parametrize("year", ["27", "2027"])
def test_citation_cannot_drop_a_written_year(year):
    task = extracted(f"by 1st January, {year}", "1st January")
    assert task.due_date == date(2027, 1, 1)
    assert task.assessment.due_time is None
    assert not task.requires_review


@pytest.mark.parametrize("wording", [
    "by 29th Dec or by 30th Dec",
    "by 29th Dec at 4 PM or by 30th Dec at 5 PM",
])
def test_written_date_alternatives_do_not_invent_a_single_deadline(wording):
    task = extracted(wording)
    assert task.due_date is None and task.assessment.due_time is None
    assert task.assessment.deadline_unclear and task.requires_review


def test_timed_event_in_place_and_previous_day_reminder(calendar):
    key = calendar.add(title="Synthetic timed deadline")
    calendar.run()
    primary = calendar.record(key).event_id
    calendar.edit(key, due_time="17:00")
    calendar.run()
    event = calendar.graph.events[primary]
    assert calendar.record(key).event_id == primary
    assert event["subject"] == "Synthetic timed deadline"
    assert event["isAllDay"] is False and event["showAs"] == "free"
    assert event["start"]["dateTime"] == "2026-12-21T17:00:00"
    assert event["end"]["dateTime"] == "2026-12-21T17:01:00"
    assert event["reminderMinutesBeforeStart"] == REMINDER_MINUTES + 17 * 60
    assert event["isReminderOn"] is True
    calendar.instant[0] += timedelta(hours=6)
    calendar.edit(key, due_time="18:00")
    calendar.run()
    assert event["isReminderOn"] is False and event["start"]["dateTime"].endswith("18:00:00")
    calendar.edit(key, due_time=None)
    calendar.run()
    assert set(calendar.graph.events) == {primary} and event["isAllDay"] is True
    assert event["reminderMinutesBeforeStart"] == REMINDER_MINUTES
    calendar.edit(key, due_time="19:00")
    calendar.edit(key, deadlines=[])
    with calendar.sessions() as session:
        assert session.get(Task, key).due_time is None
    with pytest.raises(InvalidTaskTransition, match="one confirmed date"):
        calendar.edit(key, due_time="17:00")
    calendar.run()
    assert calendar.graph.events == {}


def test_same_day_sorting_filter_and_overdue_reminder_boundary(calendar):
    early = calendar.add(due_time=time(9))
    late = calendar.add(due_time=time(17))
    date_only = calendar.add()
    deadline = datetime(2026, 12, 21, 9, tzinfo=IST)
    with calendar.sessions.begin() as session:
        tasks = [session.get(Task, key) for key in (late, date_only, early)]
        assert [task.id for task, _ in select_tasks(tasks, TaskFilters(), deadline)] == [early, late, date_only]
        assert classify_task(tasks[-1], deadline).status == DeadlineStatus.DUE_TODAY
        crossed = deadline + timedelta(seconds=1)
        assert [task.id for task, _ in select_tasks(tasks, TaskFilters(deadline=["overdue"]), crossed)] == [early]
        _, notices = reconcile_reminders(session, calendar.user_id, crossed)
        assert {notice.task.id: notice.label for notice in notices} == {
            early: "Overdue", late: "Due Today", date_only: "Due Today",
        }


def test_committed_edits_prompt_one_scan_and_periodic_fallback(calendar):
    key = calendar.add()
    sync = CalendarSync(calendar.sessions, lambda: calendar.instant[0], lambda address: calendar.graph, scheduled=True)

    def tick():
        sync.run(calendar.address, lambda: None)

    tick()
    primary = calendar.record(key).event_id
    calendar.instant[0] += timedelta(seconds=3)
    tick()
    assert [call[0] for call in calendar.graph.calls].count("list") == 1
    with pytest.raises(RuntimeError, match="rollback"):
        with calendar.sessions.begin() as session:
            edit_task(session, calendar.user_id, key, TaskEdits(title="Uncommitted edit"))
            raise RuntimeError("rollback")
    tick()
    assert [call[0] for call in calendar.graph.calls].count("list") == 1
    calendar.edit(key, title="First edit")
    calendar.edit(key, title="Committed latest edit")
    assert calendar.graph.events[primary]["subject"] != "Committed latest edit"
    tick()
    assert calendar.graph.events[primary]["subject"] == "Committed latest edit"
    assert [call[0] for call in calendar.graph.calls].count("list") == 2
    calendar.instant[0] += timedelta(minutes=2)
    tick()
    assert [call[0] for call in calendar.graph.calls].count("list") == 3
    with calendar.sessions() as session:
        assert settings_for(session, calendar.user_id).last_synced_at is not None
    with calendar.sessions.begin() as session:
        EmailService.delete_locked_email(session, session.get(Email, calendar.email_id))
    assert primary in calendar.graph.events
    tick()
    assert primary not in calendar.graph.events
    assert [call[0] for call in calendar.graph.calls].count("list") == 4
