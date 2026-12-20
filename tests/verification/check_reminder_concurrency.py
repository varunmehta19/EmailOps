"""Race two already-started disposable MySQL notification transactions."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from threading import Barrier
from uuid import uuid4

from sqlalchemy import delete

from disposable_mysql import ROOT, require_disposable

import sys

require_disposable()
sys.path.insert(0, str(ROOT))

from app.database import SessionLocal
from app.models import Email, Reminder, Task, User
from app.reminder_service import reconcile_reminders


identifier = uuid4().hex
with SessionLocal.begin() as session:
    user = User(ms_email=f"reminder-race-{identifier}@example.invalid")
    session.add(user)
    session.flush()
    email = Email(user_id=user.id, graph_message_id=identifier, received_at=datetime(2026, 12, 14))
    session.add(email)
    session.flush()
    task = Task(user_id=user.id, email_id=email.id, title="Synthetic reminder", source="llm",
                due_date=date(2026, 12, 15), dedupe_hash=identifier * 2)
    session.add(task)
    session.flush()
    account, email_id, task_id = user.id, email.id, task.id
barrier = Barrier(2, timeout=8)


def run():
    with SessionLocal.begin() as session:
        assert session.get(User, account).notification_batch is None
        barrier.wait()
        _, active = reconcile_reminders(session, account, datetime(2026, 12, 14, 4, tzinfo=timezone.utc))
        item, = active
        return item.reminder.id


try:
    with ThreadPoolExecutor(2) as pool:
        first, second = pool.submit(run), pool.submit(run)
        assert first.result(timeout=20) == second.result(timeout=20)
    print("Concurrent transactions with preexisting snapshots reused a single notification.")
    with SessionLocal.begin() as reader:
        assert reader.get(Task, task_id).status == "pending"
        with SessionLocal.begin() as writer:
            writer.get(Task, task_id).status = "done"
        _, visible = reconcile_reminders(reader, account, datetime(2026, 12, 14, 4, tzinfo=timezone.utc))
        assert not visible
    print("Reminder reconciliation saw completion committed after its initial snapshot.")
finally:
    with SessionLocal.begin() as session:
        session.execute(delete(Reminder).where(Reminder.task_id == task_id))
        session.execute(delete(Task).where(Task.id == task_id, Task.user_id == account))
        session.execute(delete(Email).where(Email.id == email_id, Email.user_id == account))
        session.execute(delete(User).where(User.id == account))
