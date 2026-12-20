"""Exercise the normal CLI with mock Graph and local Gemini SDK transport."""

import json
import sys
from datetime import datetime, timezone

import httpx2
from sqlalchemy import select

import app.real_email_service as processing
import main
from app.models import Email, EmailStatus, ProcessingLog, Task, User
from test_personal_task_persistence import _SELF, _recipients, _task
from test_preprocessing_integration import database_context, make_message
from test_real_email_extraction import active_db, mock_graph, sample_body, store_pending


def test_cli_sync_preprocess_extract_and_persist_without_backfill(active_db, monkeypatch):
    sessions, user_id = active_db
    old = store_pending(active_db, message_id="already-processed", subject="Historical")
    with sessions.begin() as session:
        session.get(Email, old.id).status = EmailStatus.PROCESSED
        session.get(User, user_id).display_name = _SELF[1]
    messages = [
        make_message(message_id="new-task", subject="Task", toRecipients=_recipients(_SELF),
                     body=sample_body("Varun, send the report by 14 December 2026.")),
        make_message(message_id="empty", subject="Status", body=sample_body("An update for reference.")),
        make_message(message_id="invalid", subject="Invalid", body=sample_body("Synthetic input.")),
        make_message(message_id="already-processed", subject="Historical"),
    ]
    sync = mock_graph(monkeypatch, active_db, messages=messages)
    monkeypatch.setattr(main, "SyncService", lambda: sync)
    monkeypatch.setattr(sys, "argv", ["main.py"])
    monkeypatch.setenv("LLM_CALL_PAUSE_SECONDS", "0")
    captured_subjects = []
    sdk_client = httpx2.Client
    extraction_service = processing.RealEmailExtractionService
    monkeypatch.setattr(processing, "RealEmailExtractionService", lambda extractor, mailbox:
                        extraction_service(extractor, mailbox, clock=lambda:
                                           datetime(2026, 12, 13, 18, 30, tzinfo=timezone.utc)))

    def respond(request):
        assert request.url.host == "generativelanguage.googleapis.com"
        wire = json.loads(request.content)
        subject = json.loads(wire["contents"][0]["parts"][0]["text"])["subject"]
        captured_subjects.append(subject)
        outcomes = {
            "Task": [_task("send the report", "Varun", "14 December 2026")],
            "Status": [],
            "Invalid": [{"title": "Schema-invalid fixture"}],
        }
        return httpx2.Response(200, json={"candidates": [{
            "content": {"parts": [{"text": json.dumps({"tasks": outcomes[subject]})}]},
            "finishReason": "STOP",
        }]})

    monkeypatch.setattr(processing.httpx2, "Client", lambda **kwargs:
                        sdk_client(transport=httpx2.MockTransport(respond), **kwargs))

    assert main.main() == 1
    assert sorted(captured_subjects) == ["Invalid", "Status", "Task"]
    with sessions() as session:
        task, = session.scalars(select(Task).where(Task.user_id == user_id)).all()
        assert task.title == "Send the report"
        assert task.extracted_priority == "normal" and task.priority == "high"
        assert not task.needs_review and task.email.graph_message_id == "new-task"
        assert task.email.body_raw and task.email.body_clean
        outcomes = dict(session.execute(
            select(Email.subject, ProcessingLog.status).join(ProcessingLog).where(Email.user_id == user_id)
        ).all())
        assert outcomes == {"Task": "tasks_found", "Status": "no_tasks", "Invalid": "invalid_response"}
    assert main.main() == 0
    assert len(captured_subjects) == 3
