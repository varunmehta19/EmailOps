"""Exercise notification acknowledgement, clear, and reset in disposable MySQL."""

from datetime import date, datetime, timezone

from sqlalchemy import select

from app.models import Reminder, Task, User
from test_local_api import _HEADERS, _TOKEN, _client, create_app
from test_personal_task_schema import task_context
from test_preprocessing_integration import database_context


def test_current_batch_read_clear_and_9am_catchup(task_context):
    sessions, account, task_id = task_context
    address = "notifications@example.invalid"
    clock = [datetime(2027, 1, 1, 3, 29, tzinfo=timezone.utc)]
    with sessions.begin() as session:
        session.get(User, account).ms_email = address
        task = session.get(Task, task_id)
        task.due_date = date(2027, 1, 1)
        task.notes = "Private synthetic note"
    app = create_app(sessions=sessions, account_reader=lambda: address, token_loader=lambda: _TOKEN,
                     clock=lambda: clock[0])
    with _client(app, headers=_HEADERS) as client:
        first = client.get("/notifications").json()
        assert first["batch"] == "2026-12-31" and first["unread"] == 1
        item, = first["items"]
        assert item["label"] == "Due Today" and item["deadline"] == "2027-01-01"
        assert "Private synthetic note" not in str(item)
        assert client.post(f"/notifications/{item['id']}/read").json()["unread"] == 0
        assert client.post(f"/notifications/{item['id']}/read").json()["items"][0]["read"]
        assert client.post("/notifications/clear", json={"batch": first["batch"]}).json()["items"] == []
        assert client.get("/notifications").json()["unread"] == 0
        clock[0] = datetime(2027, 1, 1, 3, 30, tzinfo=timezone.utc)
        second = client.get("/notifications").json()
        assert second["batch"] == "2027-01-01" and second["unread"] == 1
        assert second["items"][0]["id"] != item["id"]
        assert client.post(f"/notifications/{item['id']}/read").status_code == 404
        assert client.post("/notifications/clear", json={"batch": first["batch"]}).status_code == 409
        assert client.post("/notifications/read-all", json={"batch": second["batch"]}).json()["unread"] == 0
        with sessions() as session:
            rows = session.scalars(select(Reminder).where(Reminder.task_id == task_id)).all()
            assert [row.notification_batch for row in rows] == [date(2027, 1, 1)]


def test_completion_and_reopen_reconcile_without_recreating_id(task_context):
    sessions, account, task_id = task_context
    address = "lifecycle-notify@example.invalid"
    with sessions.begin() as session:
        session.get(User, account).ms_email = address
        session.get(Task, task_id).due_date = date(2026, 12, 15)
    app = create_app(sessions=sessions, account_reader=lambda: address, token_loader=lambda: _TOKEN,
                     clock=lambda: datetime(2026, 12, 14, 12, tzinfo=timezone.utc))
    with _client(app, headers=_HEADERS) as client:
        issued, = client.get("/notifications").json()["items"]
        assert client.post(f"/notifications/{issued['id']}/read").json()["unread"] == 0
        assert client.patch("/settings", json={"deadline_reminders_enabled": False}).status_code == 200
        assert client.get("/notifications").json()["items"] == []
        assert client.post(f"/notifications/{issued['id']}/read").status_code == 404
        assert client.patch("/settings", json={"deadline_reminders_enabled": True}).status_code == 200
        restored, = client.get("/notifications").json()["items"]
        assert restored["id"] == issued["id"] and restored["read"]
        assert client.post(f"/tasks/{task_id}/done").status_code == 200
        assert client.get("/notifications").json()["items"] == []
        assert client.post(f"/tasks/{task_id}/reopen").status_code == 200
        restored, = client.get("/notifications").json()["items"]
        assert restored["id"] == issued["id"]
        assert client.patch(f"/tasks/{task_id}", json={"deadlines": None}).status_code == 200
        assert client.get("/notifications").json()["items"] == []
