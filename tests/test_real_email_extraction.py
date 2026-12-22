"""Task 110 coverage using MySQL transactions and mocked provider responses."""

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from google.genai import errors, types
from sqlalchemy import select
from sqlalchemy.dialects import mysql

import main
import app.real_email_service as processing
import app.sync_service as sync_module
import httpx2
from app.gemini_extractor import GeminiExtractor
from app.extraction_retry import RETRY_INTERVAL, provider_on_cooldown, provider_retry_status, ready_retries
from app.models import EmailStatus, ProcessingLog, User
from app.outlook_mailbox import MessageLocation
from app.preprocessing_service import PreprocessingService
from app.real_email_gate import RealEmailExtractionDisabled, real_email_extraction_enabled
from app.sync_service import SyncService
from test_preprocessing_integration import database_context, get_email, make_message, persist_message
from test_gemini_extractor import api_error


@pytest.fixture
def active_db(database_context, monkeypatch):
    sessions, user_id = database_context
    with sessions.begin() as session:
        session.get(User, user_id).ms_email = "task110-test-mailbox@example.invalid"
    monkeypatch.setattr(processing, "SessionLocal", sessions)
    monkeypatch.setenv("ENABLE_REAL_EMAIL_EXTRACTION", "true")
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic-application-key")
    return database_context


def sample_body(content="Please send the synthetic report by Friday."):
    return {"contentType": "html", "content": f"<p>{content}</p>"}


def provider_reply(payload):
    return types.GenerateContentResponse(candidates=[
        types.Candidate(finish_reason=types.FinishReason.STOP, content=types.Content(
            role="model", parts=[types.Part(text=json.dumps(payload))],
        )),
    ])


def active_mailbox():
    return SimpleNamespace(address="task110-test-mailbox@example.invalid",
                           locate=Mock(return_value=MessageLocation("active")))


def service_for(transport, mailbox=None):
    return processing.RealEmailExtractionService(
        GeminiExtractor(transport, pause_seconds=0, sleep=lambda _: None),
        mailbox or active_mailbox(),
    )


def collect(service, user_id, **options):
    return list(service.process(user_id, **options))


def store_pending(context, **overrides):
    persist_message(context, make_message(**overrides))
    PreprocessingService.preprocess_user(context[1])
    return get_email(context, overrides.get("message_id", "synthetic-message"))


def test_provider_retry_after_is_persisted_beyond_the_minimum_cooldown(active_db):
    instant = datetime(2026, 12, 14, 9, tzinfo=timezone.utc)
    sessions, account = active_db
    email = store_pending(active_db)
    transport = Mock(side_effect=api_error(503, "1800"))
    service = processing.RealEmailExtractionService(
        GeminiExtractor(transport, pause_seconds=0, sleep=lambda _: None),
        active_mailbox(), clock=lambda: instant,
    )
    outcome, = collect(service, account)
    assert outcome["outcome"] == "temporary_failure"
    transport.assert_called_once()
    with sessions() as session:
        entry = session.scalar(select(ProcessingLog).where(ProcessingLog.email_id == email.id))
        assert entry.retry_not_before == (instant + timedelta(minutes=30)).replace(tzinfo=None)
        assert provider_on_cooldown(session, account, instant + timedelta(minutes=29))


def mock_graph(monkeypatch, context, *, initial=False, messages=None):
    sessions, user_id = context
    with sessions.begin() as session:
        user = session.get(User, user_id)
        if initial:
            user.delta_link = None
    def current_user(_):
        with sessions() as session:
            return session.get(User, user_id)
    monkeypatch.setattr(sync_module.UserService, "get_or_create_user", staticmethod(current_user))
    service = SyncService.__new__(SyncService)
    messages = messages if messages is not None else [make_message()]
    by_id = {message["id"]: message for message in messages}
    fetch = Mock(return_value=(messages, "synthetic-next"))
    def metadata(message_id):
        return {"id": message_id, "parentFolderId": "inbox"}
    service.graph_client = SimpleNamespace(
        get_user_profile=Mock(return_value={}), get_incremental_delta=fetch, get_initial_delta=fetch,
        get_folder_metadata=lambda folder: {"id": folder},
        get_message_metadata_batch=lambda ids: {key: (200, metadata(key)) for key in ids},
        get_message_metadata=metadata,
        get_inbox_message=lambda key: {**by_id[key], **metadata(key)},
    )
    return service


@pytest.mark.parametrize(("value", "enabled"), [(None, False), ("invalid", False), ("false", False), (" True ", True)])
def test_only_explicit_true_enables_real_extraction(monkeypatch, value, enabled):
    if value is None:
        monkeypatch.delenv("ENABLE_REAL_EMAIL_EXTRACTION", raising=False)
    else:
        monkeypatch.setenv("ENABLE_REAL_EMAIL_EXTRACTION", value)
    assert real_email_extraction_enabled() is enabled


@pytest.mark.parametrize("value", ["false", "true"])
def test_fresh_command_reloads_configuration(tmp_path, value):
    settings = tmp_path / ".env"
    settings.write_text(f"ENABLE_REAL_EMAIL_EXTRACTION={value}\n", encoding="utf-8")
    env = os.environ.copy()
    env.pop("ENABLE_REAL_EMAIL_EXTRACTION", None)
    completed = subprocess.run([
        sys.executable, "-B", "-c",
        "import runpy,sys; from dotenv import load_dotenv; load_dotenv(sys.argv[1]); "
        "sys.argv=['main.py','--extraction-status']; runpy.run_path('main.py',run_name='__main__')",
        str(settings),
    ], cwd=Path(__file__).resolve().parents[1], env=env, check=True, capture_output=True, text=True)
    assert completed.stdout.strip() == f"ENABLE_REAL_EMAIL_EXTRACTION={value}"


def test_disabled_and_cross_mailbox_requests_never_reach_transport(active_db, monkeypatch):
    email = store_pending(active_db)
    transport = Mock()
    service = service_for(transport)
    assert collect(service, email.user_id + 1, limit=1, email_id=email.id) == []
    monkeypatch.setenv("ENABLE_REAL_EMAIL_EXTRACTION", "false")
    with pytest.raises(RealEmailExtractionDisabled):
        collect(service, email.user_id, limit=1, email_id=email.id)
    transport.assert_not_called()


def test_previously_stored_pending_email_is_automatically_processed_once(active_db, monkeypatch):
    sync = mock_graph(monkeypatch, active_db, initial=True)
    assert sync.sync_inbox()["sync_mode"] == "initial"
    PreprocessingService.preprocess_user(active_db[1])
    transport = Mock(return_value=provider_reply({"tasks": []}))
    service = service_for(transport)
    result, = collect(service, active_db[1], capture_details=True)
    assert result["outcome"] == "no_tasks" and result["final"] == {"tasks": []}
    context = json.loads(transport.call_args.kwargs["contents"])
    assert context["subject"] == "Project report" and context["body"] == "Submit the report by Friday."
    assert result["source"]["raw_body"] == "<p>Submit the report by Friday.</p>"
    assert get_email(active_db).status == EmailStatus.PROCESSED
    assert collect(service, active_db[1]) == []
    transport.assert_called_once()


def test_real_incremental_sync_and_normal_cli_process_without_manual_email_details(active_db, monkeypatch, capsys):
    sync = mock_graph(monkeypatch, active_db, messages=[
        make_message(),
        make_message(message_id="second"),
        make_message(message_id="third"),
    ])
    transport = Mock(return_value=provider_reply({"tasks": [{
        "title": "Submit the report", "owner": None, "due_date": None, "priority": "normal",
        "requires_review": True,
        "evidence": {"task": "Submit the report by Friday.", "owner": None, "deadline": "by Friday", "priority": None},
    }]}))
    service = service_for(transport)
    monkeypatch.setattr(main, "SyncService", lambda: sync)
    monkeypatch.setattr(main, "run_real_email_extraction", lambda user_id, *, mailbox, **options:
                        service.process(user_id, **options))
    monkeypatch.setattr(sys, "argv", ["main.py"])
    assert main.main() == 0
    assert "Submit the report" in capsys.readouterr().out
    assert get_email(active_db).status == EmailStatus.PROCESSED
    assert main.main() == 0
    assert transport.call_count == 3
    assert all(get_email(active_db, key).status == EmailStatus.PROCESSED for key in ("second", "third"))
    assert transport.call_args.kwargs["config"].automatic_function_calling.disable


def test_production_sdk_entry_point_observes_real_path_wire_shape(active_db, monkeypatch):
    email = store_pending(active_db)
    actual_http_client = httpx2.Client
    requests = []
    def respond(request):
        requests.append(json.loads(request.content))
        assert request.url.host == "generativelanguage.googleapis.com"
        return httpx2.Response(200, json={
            "modelVersion": "synthetic-reported-model",
            "candidates": [{
                "content": {"parts": [{"text": '{"tasks": []}'}], "role": "model"},
                "finishReason": "STOP",
            }],
        })
    monkeypatch.setattr(processing.httpx2, "Client", lambda **kwargs: actual_http_client(
        transport=httpx2.MockTransport(respond), **kwargs,
    ))
    result, = processing.run_real_email_extraction(
        email.user_id, mailbox=active_mailbox(), limit=1, email_id=email.id, capture_details=True,
    )
    request, = requests
    assert set(request) == {"contents", "systemInstruction", "generationConfig"}
    assert json.loads(request["contents"][0]["parts"][0]["text"])["body"] == email.body_clean
    assert request["generationConfig"]["responseMimeType"] == "application/json"
    assert "synthetic-application-key" not in json.dumps(request)
    assert result["trace"]["attempts"][0]["http_status"] == 200
    assert result["trace"]["raw"] == '{"tasks": []}'
    assert result["trace"]["parsed"] == result["final"] == {"tasks": []}


def test_disabled_normal_run_still_syncs_and_preprocesses(active_db, monkeypatch):
    sync = mock_graph(monkeypatch, active_db)
    transport = Mock()
    monkeypatch.setattr(main, "SyncService", lambda: sync)
    monkeypatch.setattr(main, "run_real_email_extraction", transport)
    monkeypatch.setattr(sys, "argv", ["main.py"])
    monkeypatch.setenv("ENABLE_REAL_EMAIL_EXTRACTION", "false")
    assert main.main() == 0
    assert get_email(active_db).body_clean == "Submit the report by Friday."
    transport.assert_not_called()


def test_unpreprocessable_row_does_not_block_other_eligible_mail(active_db, monkeypatch):
    persist_message(active_db, make_message(
        message_id="unrecognized", body={"contentType": "unsupported", "content": "Synthetic raw body."},
    ))
    sync = mock_graph(monkeypatch, active_db)
    transport = Mock(return_value=provider_reply({"tasks": []}))
    monkeypatch.setattr(main, "SyncService", lambda: sync)
    monkeypatch.setattr(main, "run_real_email_extraction", lambda user_id, *, mailbox, **options:
                        service_for(transport, mailbox).process(user_id, **options))
    monkeypatch.setattr(sys, "argv", ["main.py"])
    assert main.main() == 1  # Local preprocessing still reports the failed row.
    assert get_email(active_db).status == EmailStatus.PROCESSED
    assert get_email(active_db, "unrecognized").classification_flags is None
    transport.assert_called_once()


def test_failed_extraction_retains_sync_checkpoint_and_recovers(active_db, monkeypatch):
    sync = mock_graph(monkeypatch, active_db)
    assert sync.sync_inbox()["inserted_count"] == 1
    PreprocessingService.preprocess_user(active_db[1])
    failure = errors.ServerError(503, {"error": {"message": "private provider body"}})
    transport = Mock(side_effect=[failure, failure, failure, provider_reply({"tasks": []})])
    service = service_for(transport)
    result, = collect(service, active_db[1], limit=1)
    assert result["outcome"] == "temporary_failure" and result["final"] is None
    assert len(result["trace"]["attempts"]) == 3
    assert "private provider body" not in result["error"]
    assert get_email(active_db).status == EmailStatus.FAILED
    with active_db[0]() as session:
        assert session.get(User, active_db[1]).delta_link == "synthetic-next"
        assert session.scalars(select(ProcessingLog.status).order_by(ProcessingLog.id)).all()[-1] == "temporary_failure"
    recovered, = collect(service, active_db[1], limit=1)
    assert recovered["outcome"] == "no_tasks"


def test_configuration_is_rechecked_before_provider_retry(active_db, monkeypatch):
    email = store_pending(active_db)
    def fail_and_disable(**kwargs):
        monkeypatch.setenv("ENABLE_REAL_EMAIL_EXTRACTION", "false")
        raise errors.ServerError(503, {"error": {"message": "synthetic error"}})
    transport = Mock(side_effect=fail_and_disable)
    with pytest.raises(RealEmailExtractionDisabled):
        collect(service_for(transport), email.user_id, limit=1, email_id=email.id)
    transport.assert_called_once()
    assert get_email(active_db).status == EmailStatus.PENDING


def test_changed_email_is_eligible_again_but_unchanged_copy_is_not(active_db):
    email = store_pending(active_db)
    transport = Mock(return_value=provider_reply({"tasks": []}))
    service = service_for(transport)
    assert collect(service, email.user_id, limit=1, email_id=email.id)
    persist_message(active_db, make_message())
    assert collect(service, email.user_id, limit=1) == []
    persist_message(active_db, make_message(body=sample_body("Please update the synthetic minutes.")))
    assert get_email(active_db).status == EmailStatus.PENDING
    assert collect(service, email.user_id, limit=1) == []
    PreprocessingService.preprocess_user(email.user_id)
    assert collect(service, email.user_id, limit=1)
    assert transport.call_count == 2


def test_empty_email_is_skipped_and_secret_contexts_are_blocked(active_db, caplog):
    email = store_pending(active_db, body=sample_body("API token: synthetic-application-key"))
    persist_message(active_db, make_message(
        message_id="empty", subject="", body={"contentType": "text", "content": ""},
    ))
    PreprocessingService.preprocess_user(email.user_id)
    transport = Mock()
    results = collect(service_for(transport), email.user_id, limit=5, include_history=True)
    assert [item["outcome"] for item in results] == ["context_blocked"]
    assert get_email(active_db, "empty").status == EmailStatus.SKIPPED
    transport.assert_not_called()
    assert "synthetic-application-key" not in caplog.text


def test_invalid_model_json_is_distinct_from_a_successful_empty_result(active_db, monkeypatch):
    mock_graph(monkeypatch, active_db).sync_inbox()
    PreprocessingService.preprocess_user(active_db[1])
    transport = Mock(return_value=provider_reply({"unexpected": []}))
    service = service_for(transport)
    result, = collect(service, active_db[1], limit=1)
    assert result["outcome"] == "invalid_response" and result["final"] is None
    assert collect(service, active_db[1], limit=1) == []
    transport.assert_called_once()
    transport.return_value = provider_reply({"tasks": []})
    repeated, = collect(service, active_db[1], limit=1, include_history=True)
    assert repeated["outcome"] == "no_tasks"


@pytest.mark.parametrize("recover", [True, False])
def test_invalid_provider_output_has_one_delayed_automatic_retry(active_db, recover):
    email = store_pending(active_db)
    PreprocessingService.preprocess_user(email.user_id)
    bad = provider_reply({"unexpected": []})
    transport = Mock(side_effect=[bad, provider_reply({"tasks": []}) if recover else bad])
    now = [datetime.now(timezone.utc).replace(microsecond=0)]
    service = service_for(transport)
    service.clock = lambda: now[0]
    first, = collect(service, email.user_id, limit=1)
    assert first["outcome"] == "invalid_response"
    assert get_email(active_db).status == EmailStatus.FAILED
    assert collect(service, email.user_id) == []
    with active_db[0]() as session:
        assert not ready_retries(session, email.user_id, now[0])
        assert not provider_on_cooldown(session, email.user_id, now[0])
    now[0] += RETRY_INTERVAL
    with active_db[0]() as session:
        assert ready_retries(session, email.user_id, now[0])
    second, = collect(service, email.user_id, limit=1)
    assert second["outcome"] == ("no_tasks" if recover else "invalid_response")
    assert get_email(active_db).status == (EmailStatus.PROCESSED if recover else EmailStatus.FAILED)
    now[0] += RETRY_INTERVAL
    assert collect(service, email.user_id) == []
    assert transport.call_count == 2


@pytest.mark.parametrize("status", [429, 503])
def test_provider_stop_preserves_later_work_and_next_normal_run_drains_it(active_db, status):
    for message_id in ("first", "second", "third"):
        persist_message(active_db, make_message(message_id=message_id))
    PreprocessingService.preprocess_user(active_db[1])
    error_type = errors.ClientError if status == 429 else errors.ServerError
    error = error_type(status, {"error": {"message": "mock provider unavailable"}})
    transport = Mock(side_effect=[
        provider_reply({"tasks": []}), error, error, error,
        provider_reply({"tasks": []}), provider_reply({"tasks": []}),
    ])
    service = service_for(transport)
    first_run = collect(service, active_db[1])
    assert [item["outcome"] for item in first_run] == ["no_tasks", "temporary_failure"]
    assert len(first_run[1]["trace"]["attempts"]) == 3
    assert all(attempt["http_status"] == status for attempt in first_run[1]["trace"]["attempts"])
    assert processing.extraction_counts(active_db[1])["eligible"] == 2
    assert processing.extraction_counts(active_db[1])["retryable"] == 1
    with active_db[0]() as session:
        deadline, limited = provider_retry_status(session, active_db[1], datetime.now(timezone.utc))
        assert deadline is not None and limited == (status == 429)
    assert get_email(active_db, "first").status == EmailStatus.PENDING
    assert [item["outcome"] for item in collect(service, active_db[1])] == ["no_tasks", "no_tasks"]
    assert collect(service, active_db[1]) == []
    assert transport.call_count == 6


def test_concurrent_worker_skips_a_claimed_row(monkeypatch):
    candidate_session = Mock()
    candidate_session.scalars.return_value.all.return_value = [7]
    locked_session = Mock()
    locked_session.scalar.return_value = None  # MySQL skipped the locked email.
    sessions = Mock()
    sessions.return_value.__enter__ = Mock(return_value=candidate_session)
    sessions.return_value.__exit__ = Mock()
    sessions.begin.return_value.__enter__ = Mock(return_value=locked_session)
    sessions.begin.return_value.__exit__ = Mock()
    monkeypatch.setattr(processing, "SessionLocal", sessions)
    monkeypatch.setenv("ENABLE_REAL_EMAIL_EXTRACTION", "true")
    transport = Mock()
    assert collect(service_for(transport), 1, limit=1) == []
    locking_query = locked_session.scalar.call_args.args[0]
    assert "FOR UPDATE SKIP LOCKED" in str(locking_query.compile(dialect=mysql.dialect()))
    transport.assert_not_called()
