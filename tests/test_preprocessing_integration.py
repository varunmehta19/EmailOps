"""MySQL integration tests for email preprocessing."""

import json
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

import app.preprocessing_service as preprocessing_module
import app.sync_service as sync_module

from app.database import engine
from app.email_service import EmailService
from app.extraction_prompt import build_extraction_prompt
from app.gemini_extractor import GeminiExtractor
from app.models import Email, EmailStatus, User
from app.preprocessing_service import PreprocessingService
from app.sync_service import SyncService
from app.synthetic_email_gate import SyntheticEmailGateError


@pytest.fixture
def database_context(monkeypatch):
    """Isolate synthetic database changes using a rollback transaction."""

    with engine.connect() as connection:
        transaction = connection.begin()

        sessions = sessionmaker(
            bind=connection,
            autoflush=False,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        )

        monkeypatch.setattr(
            preprocessing_module, "SessionLocal", sessions
        )

        monkeypatch.setattr(
            sync_module, "SessionLocal", sessions
        )

        try:
            with sessions.begin() as session:
                user = User(
                    ms_email=f"synthetic-{uuid4().hex}@example.invalid",
                    display_name="Synthetic Integration User",
                    delta_link="synthetic-checkpoint-original",
                )

                session.add(user)
                session.flush()

                user_id = user.id

            yield sessions, user_id

        finally:
            transaction.rollback()


def make_message(message_id="synthetic-message", **overrides):
    """Construct a synthetic Microsoft Graph message."""

    message = {
        "id": message_id,
        "subject": "Project report",
        "receivedDateTime": "2026-12-11T10:00:00Z",
        "from": {
            "emailAddress": {
                "name": "Synthetic Sender",
                "address": "noreply@example.invalid",
            }
        },
        "body": {
            "contentType": "html",
            "content": "<p>Submit the report by Friday.</p>",
        },
        "internetMessageHeaders": [
            {
                "name": "Auto-Submitted",
                "value": "auto-generated",
            }
        ],
        "hasAttachments": False,
    }

    message.update(overrides)

    return message


def persist_message(context, message):
    """Persist a synthetic message through the existing email service."""

    sessions, user_id = context

    with sessions.begin() as session:
        EmailService.upsert_email(
            session, user_id, message
        )


def get_email(context, message_id="synthetic-message"):
    """Retrieve a persisted synthetic email."""

    sessions, user_id = context

    with sessions() as session:
        return session.execute(
            select(Email).where(
                Email.user_id == user_id,
                Email.graph_message_id == message_id,
            )
        ).scalar_one()


def test_preprocessing_persistence(database_context):
    message = make_message()

    persist_message(database_context, message)

    _, user_id = database_context

    result = PreprocessingService.preprocess_user(user_id)

    assert result["preprocessed_count"] == 1
    assert result["failed_count"] == 0

    email = get_email(database_context)

    assert email.body_raw == message["body"]["content"]
    assert email.body_clean == "Submit the report by Friday."
    assert email.status == EmailStatus.PENDING
    assert email.skip_reason is None

    assert set(email.classification_flags) == {
        "automated_sender",
        "automatically_generated",
        "short_body",
    }


def test_repeat_processing(database_context):
    message = make_message()

    persist_message(database_context, message)

    _, user_id = database_context

    first = PreprocessingService.preprocess_user(user_id)
    second = PreprocessingService.preprocess_user(user_id)

    assert first["preprocessed_count"] == 1
    assert second["preprocessed_count"] == 0

    persist_message(database_context, message)

    third = PreprocessingService.preprocess_user(user_id)

    assert third["preprocessed_count"] == 0


def test_updated_email_invalidation(database_context):
    message = make_message()

    persist_message(database_context, message)

    _, user_id = database_context

    PreprocessingService.preprocess_user(user_id)

    original_email = get_email(database_context)

    message["body"]["content"] = (
        "<p>Submit the report by Monday instead.</p>"
    )

    persist_message(database_context, message)

    updated_email = get_email(database_context)

    assert updated_email.id == original_email.id
    assert updated_email.body_clean is None
    assert updated_email.classification_flags is None

    result = PreprocessingService.preprocess_user(user_id)

    assert result["preprocessed_count"] == 1

    final_email = get_email(database_context)

    assert final_email.body_clean == (
        "Submit the report by Monday instead."
    )


def test_empty_email_and_unknown_attachments(database_context):
    empty_message = make_message(
        "empty-message",
        subject="",
        body={
            "contentType": "text",
            "content": "",
        },
    )

    unknown_message = make_message(
        "unknown-attachments",
        subject="",
        body={
            "contentType": "text",
            "content": "",
        },
    )

    unknown_message.pop("hasAttachments")

    persist_message(database_context, empty_message)
    persist_message(database_context, unknown_message)

    _, user_id = database_context

    result = PreprocessingService.preprocess_user(user_id)

    assert result["preprocessed_count"] == 2
    assert result["skipped_count"] == 1

    empty_email = get_email(
        database_context, "empty-message"
    )

    unknown_email = get_email(
        database_context, "unknown-attachments"
    )

    assert empty_email.status == EmailStatus.SKIPPED
    assert empty_email.skip_reason == "empty_email"

    assert unknown_email.status == EmailStatus.PENDING
    assert unknown_email.has_attachments is None
    assert "attachment_status_unknown" in (
        unknown_email.classification_flags
    )


def test_preprocessing_failure_recovery(database_context):
    invalid_message = make_message(
        "invalid-message",
        body={
            "contentType": "xml",
            "content": "Review the report.",
        },
    )

    persist_message(database_context, invalid_message)
    persist_message(database_context, make_message())

    _, user_id = database_context

    result = PreprocessingService.preprocess_user(user_id)

    assert result["preprocessed_count"] == 1
    assert result["failed_count"] == 1

    failed_email = get_email(
        database_context, "invalid-message"
    )

    assert failed_email.classification_flags is None

    invalid_message["body"]["contentType"] = "text"

    persist_message(database_context, invalid_message)

    retry_result = PreprocessingService.preprocess_user(user_id)

    assert retry_result["preprocessed_count"] == 1
    assert retry_result["failed_count"] == 0

    recovered_email = get_email(
        database_context, "invalid-message"
    )

    assert recovered_email.body_clean == "Review the report."


def test_synchronization_checkpoint_preservation(
    database_context, monkeypatch
):
    sessions, user_id = database_context

    with sessions() as session:
        user = session.get(User, user_id)

    def get_incremental_delta(delta_link):
        assert delta_link == "synthetic-checkpoint-original"

        return (
            [make_message()],
            "synthetic-checkpoint-updated",
        )

    monkeypatch.setattr(
        sync_module.UserService,
        "get_or_create_user",
        staticmethod(lambda profile: user),
    )

    service = SyncService.__new__(SyncService)

    service.graph_client = SimpleNamespace(
        get_user_profile=lambda: {},
        get_incremental_delta=get_incremental_delta,
        get_folder_metadata=lambda folder: {"id": folder},
        get_message_metadata_batch=lambda ids: {
            key: (200, {"id": key, "parentFolderId": "inbox"}) for key in ids
        },
        get_inbox_message=lambda key: {**make_message(key), "parentFolderId": "inbox"},
    )

    sync_result = service.sync_inbox()

    assert sync_result["sync_mode"] == "incremental"
    assert sync_result["processed_count"] == 1

    preprocessing_result = (
        PreprocessingService.preprocess_user(user_id)
    )

    assert preprocessing_result["preprocessed_count"] == 1

    email = get_email(database_context)
    prompt = build_extraction_prompt(email, timezone_name="Asia/Kolkata")
    context = json.loads(prompt.email_context)
    assert context["body"] == email.body_clean == "Submit the report by Friday."
    assert email.body_raw == "<p>Submit the report by Friday.</p>"
    assert context["received_at_local"] == "2026-12-11T15:30:00+05:30"
    assert context["classification_flags"] == email.classification_flags
    transport = Mock()
    extractor = GeminiExtractor(transport, model="synthetic-test")
    with pytest.raises(SyntheticEmailGateError, match="fixture ID"):
        extractor.extract(prompt.email_context)
    transport.assert_not_called()

    with sessions() as session:
        database_user = session.get(User, user_id)

        assert database_user.delta_link == (
            "synthetic-checkpoint-updated"
        )
