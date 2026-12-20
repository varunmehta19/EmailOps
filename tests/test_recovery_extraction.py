"""Synthetic integrated coverage for the reported recovery cases."""

from datetime import date, datetime, timezone
from unittest.mock import Mock

import pytest

from test_personal_task_persistence import _OTHER, _SELF, _rows, _service, _store, _task
from test_preprocessing_integration import database_context
from test_real_email_extraction import active_db, collect, provider_reply, service_for
from app.extraction_deadlines import resolve_deadline
from app.outlook_mailbox import OutlookMailbox


def _extract_with_graph(active_db, email, recipients, provider_tasks):
    graph = Mock()
    graph.get_folder_metadata.return_value = {"id": "inbox"}
    graph.get_message_metadata.return_value = {
        "id": email.graph_message_id, "parentFolderId": "inbox", "toRecipients": recipients,
    }
    service = service_for(
        Mock(return_value=provider_reply({"tasks": provider_tasks})), OutlookMailbox(graph, _SELF[0]),
    )
    service.clock = lambda: datetime(2026, 12, 19, 10, tzinfo=timezone.utc)
    collect(service, email.user_id)
    graph.get_message_metadata.assert_called_with(email.graph_message_id)
    return _rows(active_db, email.id)


@pytest.mark.parametrize(("subject", "greeting", "action", "deadline", "day"), [
    ("Weekly Performance Report", "Hi Varun,\n", "prepare and submit the weekly performance report", "17 December 2026", 17),
    ("Sales Report", "Hi Varun,\n", "send the sales report", "tomorrow", 17),
    ("Meeting Minutes", "Hi Varun, hope you are well.\n", "send the minutes", "today EOD", 16),
    ("", "Hi, how are you?\nVarun, ", "send the Q3 report", "tomorrow", 17),
    ("Report", "Hi Varun, hope you are well.\nVarun, ", "send the report", "tomorrow", 17),
])
def test_same_name_sender_and_recipient_route_direct_request(active_db, subject, greeting, action, deadline, day):
    request = f"{greeting}please {action} by {deadline}.\nThanks."
    email = _store(active_db, request, to=(_SELF,), subject=subject,
                   receivedDateTime="2026-12-16T06:00:00Z",
                   **{"from": {"emailAddress": {"address": "sender@example.invalid", "name": _SELF[1]}}})
    provider_task = _task(action, deadline=deadline)
    provider_task["requires_review"] = True
    service = _service([provider_task])
    service.clock = lambda: datetime(2026, 12, 16, 8, tzinfo=timezone.utc)
    collect(service, email.user_id)
    task, = _rows(active_db, email.id)
    assert not task.needs_review
    assert task.due_date == date(2026, 12, day)
    assert task.priority == "high"


def test_project_deliverables_keep_two_personal_tasks_and_exclude_other_recipient(active_db):
    email = _store(
        active_db,
        "Varun, please send the project summary by 21 December 2026. "
        "Varun, please organize the shared folder when you have time. Rahul, prepare the budget.",
        to=(_SELF, _OTHER), subject="Project Deliverables", receivedDateTime="2026-12-16T06:00:00Z",
    )
    low = _task("organize the shared folder", "Varun")
    low["priority"] = "low"
    low["evidence"]["priority"] = "when you have time"
    service = _service([
        _task("send the project summary", "Varun", "21 December 2026"),
        low,
        _task("prepare the budget", "Rahul"),
    ])
    service.clock = lambda: datetime(2026, 12, 16, 8, tzinfo=timezone.utc)
    collect(service, email.user_id)
    tasks = _rows(active_db, email.id)
    assert [(task.title, task.due_date, task.priority) for task in tasks] == [
        ("Send the project summary", date(2026, 12, 21), "normal"),
        ("Organize the shared folder", None, "low"),
    ]
    assert all(task.owner == _SELF[1] and not task.needs_review for task in tasks)


@pytest.mark.parametrize(("case", "expected"), [
    ("missing label", "confirmed"), ("address label", "confirmed"),
    ("multiple recipients", "review"), ("cc only", "excluded"),
    ("other recipient assignment", "excluded"), ("conditional", "review"),
    ("different greeting", "review"), ("missing fresh recipient", "review"),
])
def test_weekly_sales_report_through_graph_recipient_parser(active_db, case, expected):
    to = (_SELF,)
    cc = ()
    greeting = "Hi Varun,"
    action = "prepare and submit the weekly sales report"
    instruction = f"Please {action} by tomorrow."
    provider_task = _task(action, "Varun", "tomorrow")
    if case == "multiple recipients":
        to = (_SELF, _OTHER)
    elif case == "cc only":
        to, cc = (_OTHER,), (_SELF,)
        greeting = "Hi Rahul,"
        provider_task = _task(action, "Rahul", "tomorrow")
    elif case == "other recipient assignment":
        to = (_SELF, _OTHER)
        instruction = f"Rahul, please {action} by tomorrow."
        provider_task = _task(action, "Rahul", "tomorrow")
    elif case == "conditional":
        instruction = f"Please {action} by tomorrow if the numbers are approved."
    elif case == "different greeting":
        greeting = "Hi Unknown,"

    email = _store(
        active_db, f"{greeting}\n\n{instruction}\n\nThanks,\nVarun",
        to=to, cc=cc, subject="Weekly Sales Report", receivedDateTime="2026-12-19T09:31:28Z",
        **{"from": {"emailAddress": {"address": "sender@example.invalid", "name": _SELF[1]}}},
    )
    recipients = []
    for address, name in to:
        if address == _SELF[0]:
            if case == "missing fresh recipient":
                continue
            identity = {"address": address}
            if case == "address label":
                identity["name"] = address
        else:
            identity = {"address": address, "name": name}
        recipients.append({"emailAddress": identity})
    tasks = _extract_with_graph(active_db, email, recipients, [provider_task])
    if expected == "excluded":
        assert not tasks
        return
    task, = tasks
    assert task.needs_review == (expected == "review")
    assert task.due_date == date(2026, 12, 20)
    assert task.priority == "high"
    assert task.llm_raw["owner_address"] == (_SELF[0] if expected == "confirmed" else None)


@pytest.mark.parametrize("case", [
    "bullet", "numbered", "intro condition", "item condition", "explicit override",
    "separate paragraph", "same-name assignment", "conditional third party", "preceding condition",
    "negated intro",
])
def test_list_scope_and_third_party_assignment_through_graph(active_db, case):
    intro = "Please complete the following activities:"
    first = "Prepare the project presentation by 23 December 2026."
    second = "Update the project documentation whenever convenient. This is not urgent."
    budget = "Rahul will handle the budget spreadsheet by tomorrow."
    first_evidence, second_evidence = "Prepare the project presentation", "Update the project documentation"
    budget_evidence = "Rahul will handle the budget spreadsheet"
    first_review = second_review = False
    excluded = {"budget"}
    markers = ("1.", "2.") if case == "numbered" else ("-", "-")
    boundary = ""

    if case == "intro condition":
        intro = "If the plan is approved, please complete the following activities:"
        first_review = second_review = True
    elif case == "preceding condition":
        intro = "Only if the plan is approved.\n\n" + intro
        first_review = second_review = True
    elif case == "negated intro":
        intro = "Please do not start the following activities:"
        first_review = second_review = True
    elif case == "item condition":
        first = first.rstrip(".") + " if the plan is approved."
        first_review = True
    elif case == "explicit override":
        second = "Rahul will " + second[0].lower() + second[1:]
        second_evidence = "Rahul will update the project documentation"
        excluded.add("second")
    elif case == "separate paragraph":
        boundary = "\n\nNotes from the meeting:"
        second_review = True
    elif case == "same-name assignment":
        budget = budget.replace("Rahul", "Varun")
        budget_evidence = budget_evidence.replace("Rahul", "Varun")
        excluded.clear()
    elif case == "conditional third party":
        budget = budget.rstrip(".") + " if the plan is approved."
        excluded.clear()

    body = f"Hi Varun,\n\n{intro}\n\n{markers[0]} {first}{boundary}\n{markers[1]} {second}\n\n{budget}\n\nThanks,\nVarun"
    email = _store(
        active_db, body, to=(_SELF,), subject="Project Deliverables and Responsibilities",
        receivedDateTime="2026-12-19T10:48:28Z",
        **{"from": {"emailAddress": {"address": "sender@example.invalid", "name": _SELF[1]}}},
    )
    first_task = _task(first_evidence, deadline="23 December 2026")
    second_task = _task(second_evidence)
    second_task.update(priority="low")
    second_task["evidence"]["priority"] = "not urgent"
    budget_task = _task(budget_evidence, deadline="tomorrow")
    for task in (first_task, second_task, budget_task):
        task["requires_review"] = True
    tasks = _extract_with_graph(
        active_db, email, [{"emailAddress": {"address": _SELF[0]}}], [first_task, second_task, budget_task],
    )
    expected = {
        "first": (first_task, first_review, date(2026, 12, 23), "normal"),
        "second": (second_task, second_review, None, "low"),
        "budget": (budget_task, True, date(2026, 12, 20), "high"),
    }
    assert len(tasks) == len(expected) - len(excluded)
    for task, (provider, needs_review, due, priority) in zip(
        tasks, (row for key, row in expected.items() if key not in excluded), strict=True,
    ):
        assert (task.title, task.needs_review, task.due_date, task.priority) == (
            provider["title"], needs_review, due, priority,
        )
        assert task.llm_raw["evidence"]["task"] == provider["evidence"]["task"]
        if not needs_review:
            assert task.llm_raw["owner_address"] == _SELF[0]


@pytest.mark.parametrize(("phrase", "day"), [
    ("by EOD", 16), ("by end of day", 16), ("TODAY eod", 16),
    ("tomorrow EOD", 17), ("Friday EOD", 18), ("21 December 2026 EOD", 21),
])
def test_eod_qualifier_uses_received_day_or_explicit_day(phrase, day):
    assert resolve_deadline(phrase, date(2026, 12, 16)) == (True, date(2026, 12, day))
