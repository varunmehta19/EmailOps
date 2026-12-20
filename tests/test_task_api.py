"""Check account-scoped task listing, detail and actions against MySQL."""

from datetime import date, datetime, timezone

import pytest

from app.email_service import EmailService
from app.models import Email, Task, User
from app.task_api import safe_outlook_link
from test_local_api import _HEADERS, _TOKEN, _client, create_app
from test_preprocessing_integration import database_context, make_message


_ADDRESS = "task-api-mailbox@example.invalid"
_LINK = "https://outlook.office365.com/owa/?ItemID=AAMkABC%3D&exvsurl=1&viewmodel=ReadMessageItem"


@pytest.fixture
def task_api(database_context):
    sessions, user_id = database_context
    ids = {}
    with sessions.begin() as session:
        session.get(User, user_id).ms_email = _ADDRESS
        other = User(ms_email="other-task-api@example.invalid")
        session.add(other)
        session.flush()
        for index, (title, day, status, review, owner) in enumerate([
            ("Review budget", date(2026, 12, 14), "pending", False, user_id),
            ("Archive draft", date(2026, 12, 18), "pending", False, user_id),
            ("Urgent handoff", None, "pending", False, user_id),
            ("Possible approval", None, "pending", True, user_id),
            ("Completed sample", None, "done", False, user_id),
            ("Discarded sample", None, "dismissed", True, user_id),
            ("Private other account", None, "pending", False, other.id),
        ]):
            email_id, _, _ = EmailService.upsert_email(session, owner, make_message(
                message_id=f"task-api-{index}", subject=f"Source {title}", webLink=_LINK,
            ))
            task = Task(
                title=title, due_date=day, status=status, needs_review=review, user_id=owner,
                email_id=email_id, source="llm", dedupe_hash=f"{index:064x}",
                explicit_urgency=index == 2, explicit_non_urgency=index == 1,
                llm_raw={"evidence": {"task": "Synthetic task evidence"}} if review else None,
            )
            session.add(task)
            session.flush()
            ids[title] = task.id
    application = create_app(
        sessions=sessions, account_reader=lambda: _ADDRESS, token_loader=lambda: _TOKEN,
        clock=lambda: datetime(2026, 12, 14, tzinfo=timezone.utc),
    )
    with _client(application, headers=_HEADERS) as client:
        yield client, ids


def test_lists_filters_and_sorts_are_account_scoped(task_api):
    client, _ = task_api
    response = client.get("/tasks")
    assert response.status_code == 200
    pending = response.json()
    assert pending["total"] == pending["matched"] == 3
    assert [item["title"] for item in pending["items"]] == [
        "Review budget", "Archive draft", "Urgent handoff",
    ]
    filtered = client.get("/tasks", params=[
        ("deadline", "due_today"), ("deadline", "upcoming"), ("priority", "high"),
    ]).json()
    assert filtered["total"] == 3 and filtered["matched"] == 1
    assert filtered["items"][0]["title"] == "Review budget"
    low = client.get("/tasks", params={"priority": "low", "q": "SYNTHETIC SENDER"}).json()
    assert low["items"][0]["title"] == "Archive draft"
    by_priority = client.get("/tasks", params={"sort": "priority"}).json()
    assert [item["title"] for item in by_priority["items"]] == [
        "Review budget", "Urgent handoff", "Archive draft",
    ]
    by_name = client.get("/tasks", params={"sort": "title"}).json()
    assert by_name["items"][0]["title"] == "Archive draft"
    for view, title in [
        ("review", "Possible approval"), ("completed", "Completed sample"), ("discarded", "Discarded sample"),
    ]:
        items = client.get("/tasks", params={"view": view}).json()["items"]
        assert [item["title"] for item in items] == [title]


def test_review_details_edit_and_state_actions(task_api):
    client, ids = task_api
    review = f"/tasks/{ids['Possible approval']}"
    pending = f"/tasks/{ids['Review budget']}"
    detail = client.get(review).json()
    assert detail["review_evidence"] == ["Synthetic task evidence"]
    assert detail["outlook_link"] == _LINK
    assert "llm_raw" not in detail and "sender_email" not in detail
    assert client.get(pending).json()["review_evidence"] == []
    assert client.post(f"{review}/done").status_code == 409
    edited = client.patch(review, json={
        "title": "Updated approval", "notes": "Local synthetic note", "deadlines": ["2026-12-15"],
        "priority": "low",
    })
    assert edited.status_code == 200 and edited.json()["needs_review"]
    assert client.post(f"{review}/discard").json()["status"] == "dismissed"
    assert client.post(f"{review}/restore").json()["needs_review"]
    assert not client.post(f"{review}/confirm").json()["needs_review"]
    assert client.post(f"{review}/done").json()["completed_at"] is not None
    assert client.post(f"{review}/done").json()["status"] == "done"
    assert client.post(f"{review}/reopen").json()["status"] == "pending"
    assert client.patch(review, json={"priority": "automatic"}).json()["priority"] == "high"


def test_unavailable_resources_and_invalid_inputs_are_safe(task_api):
    client, ids = task_api
    other = f"/tasks/{ids['Private other account']}"
    assert client.get(other).status_code == 404
    assert client.patch(other, json={"notes": "Blocked"}).status_code == 404
    assert client.post(f"{other}/discard").status_code == 404
    pending = f"/tasks/{ids['Review budget']}"
    invalid = client.patch(pending, json={"owner": "private@example.invalid"})
    assert invalid.status_code == 422 and "private@example.invalid" not in invalid.text
    assert client.get("/tasks", params={"user_id": 2}).status_code == 422
    assert client.post("/tasks", json={"title": "Manual"}).status_code == 405
    assert client.delete(pending).status_code == 405


@pytest.mark.parametrize("value", [
    "javascript:alert(1)",
    "https://outlook.office365.com.evil.invalid/owa/?ItemID=abc",
    "https://username@outlook.office365.com/owa/?ItemID=abc",
    "https://outlook.office365.com/owa/?ItemID=abc&url=https://example.invalid",
    "https://outlook.office365.com/owa/?viewmodel=ReadMessageItem",
    "https://outlook.office365.com/owa/?ItemID=abc&ItemID=xyz",
    "https://outlook.office365.com:442/owa/?ItemID=abc",
])
def test_untrusted_outlook_links_are_unavailable(value):
    assert safe_outlook_link(value) is None
