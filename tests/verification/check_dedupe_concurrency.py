"""Use independent MySQL transactions to race copies of a synthetic message."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from threading import Barrier
from uuid import uuid4

from sqlalchemy import delete, select

from disposable_mysql import ROOT, require_disposable

import sys

require_disposable()
sys.path.insert(0, str(ROOT))

from app.database import SessionLocal
from app.extraction_schemas import ExtractedTask, TaskAssessment, TaskEvidence, TaskExtractionResult
from app.models import Email, Task, User
from app.task_persistence import persist_personal_tasks

stamp = uuid4().hex
accounts = [f"race-{stamp}-{number}@example.invalid" for number in range(2)]
print(f"Synthetic race identifier: {stamp}", flush=True)
with SessionLocal.begin() as session:
    users = [User(ms_email=address, display_name="Synthetic Account") for address in accounts]
    session.add_all(users)
    session.flush()
    emails = [
        Email(
            user_id=user.id, graph_message_id=f"{stamp}-{number}", subject="Synthetic race",
            received_at=datetime(2026, 12, 14, 9), sender_email="sender@example.invalid",
            internet_message_id=f"<{stamp}@example.invalid>",
            body_raw="Send the synthetic memo.", body_clean="Send the synthetic memo.",
        )
        for number, user in enumerate((users[0], users[0], users[1]))
    ]
    session.add_all(emails)
    session.flush()
    account_ids = [user.id for user in users]
    email_ids = [email.id for email in emails]

barrier = Barrier(2, timeout=8)


def persist(email_id, address, *, race=False):
    with SessionLocal.begin() as session:
        email = session.scalar(select(Email).where(Email.id == email_id).with_for_update())
        action = ExtractedTask(
            title="Send the synthetic memo", owner=address, due_date=None, priority="normal",
            evidence=TaskEvidence(task="Send the synthetic memo", owner=address, deadline=None, priority=None),
            requires_review=False,
        ).with_assessment(TaskAssessment(action_grounded=True))
        if race:
            barrier.wait()
        return persist_personal_tasks(
            session, email, TaskExtractionResult(tasks=[action]), mailbox_address=address,
            recipient_names={},
        )


try:
    with ThreadPoolExecutor(2) as workers:
        outcomes = [workers.submit(persist, key, accounts[0], race=True) for key in email_ids[:2]]
        assert sorted(future.result(timeout=20) for future in outcomes) == [0, 1]
    assert persist(email_ids[2], accounts[1]) == 1
    with SessionLocal() as session:
        tasks = session.scalars(select(Task).where(Task.user_id.in_(account_ids))).all()
        assert {task.user_id for task in tasks} == set(account_ids)
        assert len(tasks) == len({task.dedupe_hash for task in tasks}) == 2
    print("Concurrent message copies produced one task; independent account produced its own task.")
finally:
    with SessionLocal.begin() as session:
        session.execute(delete(Task).where(Task.user_id.in_(account_ids), Task.email_id.in_(email_ids)))
        session.execute(delete(Email).where(Email.user_id.in_(account_ids), Email.id.in_(email_ids)))
        session.execute(delete(User).where(User.id.in_(account_ids), User.ms_email.in_(accounts)))
