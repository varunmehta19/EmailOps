"""MySQL deletion and eligibility checks using mocked Graph and Gemini."""

from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import httpx
import pytest
from google.genai import errors
from sqlalchemy import select

from app.email_service import EmailService
from app.models import Email, EmailStatus, ProcessingLog, Reminder, Task, User
from app.outlook_mailbox import DELETED, UNKNOWN, MessageLocation
from app.preprocessing_service import PreprocessingService
from test_preprocessing_integration import database_context, get_email, make_message
from test_real_email_extraction import (
    active_db, active_mailbox, collect, mock_graph, provider_reply, service_for, store_pending,
)


def missing_graph_message(code="ErrorItemNotFound", status=404):
    request = httpx.Request("GET", "https://graph.microsoft.com/v1.0/me/messages/synthetic")
    return httpx.HTTPStatusError("Synthetic Graph response", request=request, response=httpx.Response(
        status, request=request, json={"error": {"code": code}},
    ))


def configure_mailbox(sync, placements, *, batch_overrides=None):
    """Provide current message locations independently of the delta response."""
    batch_overrides = batch_overrides or {}
    folders = {
        "inbox": "msgfolderroot", "deleteditems": "msgfolderroot", "msgfolderroot": None,
        "recoverableitemsdeletions": "recoverable-root", "archive": "msgfolderroot",
        "under-deleted": "deleteditems", "purges": "recoverable-root",
        "versions": "recoverable-root", "recoverable-root": "store-root", "store-root": None,
        "active-folder-called-purges": "archive",
    }

    def metadata(key):
        placement = placements[key]
        if isinstance(placement, Exception):
            raise placement
        return {
            "id": key, "parentFolderId": placement,
            "toRecipients": [{"emailAddress": {"name": "Synthetic Recipient", "address": "user@example.invalid"}}],
        }

    def batch(keys):
        results = {}
        for key in keys:
            if key in batch_overrides:
                results[key] = batch_overrides[key]
                continue
            try:
                results[key] = (200, metadata(key))
            except httpx.HTTPStatusError as exc:
                results[key] = (exc.response.status_code, exc.response.json())
        return results

    sync.graph_client.get_folder_metadata = Mock(side_effect=lambda key: {
        "id": key, "parentFolderId": folders[key],
        "displayName": "Purges" if key in {"purges", "active-folder-called-purges"} else key,
    })
    sync.graph_client.get_message_metadata_batch = Mock(side_effect=batch)
    sync.graph_client.get_message_metadata = Mock(side_effect=metadata)
    sync.graph_client.get_inbox_message = Mock(side_effect=lambda key: {**make_message(key), **metadata(key)})
    sync.graph_client.personal_mailbox = True
    return sync.graph_client


def email_ids(context):
    sessions, user_id = context
    with sessions() as session:
        return set(session.scalars(select(Email.graph_message_id).where(Email.user_id == user_id)).all())


@pytest.mark.parametrize("folder", ["deleteditems", "recoverableitemsdeletions", "purges", "under-deleted", None])
def test_deleted_before_initial_sync_never_hydrates_or_submits(active_db, monkeypatch, folder):
    key = "deleted-before-sync"
    sync = mock_graph(monkeypatch, active_db, initial=True, messages=[
        make_message(key), {"id": key, "@removed": {"reason": "deleted"}},
    ])
    graph = configure_mailbox(sync, {key: folder or missing_graph_message()})
    result = sync.sync_inbox()
    assert result["checkpoint_saved"] and result["inserted_count"] == 0 and result["removed_count"] == 1
    assert result["excluded_deleted_count"] == 1
    assert email_ids(active_db) == set()
    graph.get_inbox_message.assert_not_called()
    transport = Mock()
    assert collect(service_for(transport, sync.mailbox), active_db[1]) == []
    transport.assert_not_called()


def add_dependents(session, email, label):
    task = Task(user_id=email.user_id, email_id=email.id, title="Synthetic task", source="llm",
                dedupe_hash=label * 64, llm_raw={"synthetic": label})
    session.add(task)
    session.flush()
    session.add(Reminder(task_id=task.id, remind_at=email.received_at, kind="due_soon"))
    return task.id


def test_purge_after_extraction_removes_dependencies_and_preserves_other_mailboxes(active_db, monkeypatch):
    sessions, user_id = active_db
    purged = store_pending(active_db, message_id="to-purge")
    kept = store_pending(active_db, message_id="stay-active")
    transport = Mock(return_value=provider_reply({"tasks": []}))
    assert len(collect(service_for(transport), user_id)) == 2
    with sessions.begin() as session:
        purged_task = add_dependents(session, purged, "a")
        kept_task = add_dependents(session, kept, "b")
        other_user = User(ms_email=f"synthetic-{uuid4().hex}@example.invalid")
        session.add(other_user)
        session.flush()
        other_id, _, _ = EmailService.upsert_email(session, other_user.id, make_message("to-purge"))
        other_task = add_dependents(session, session.get(Email, other_id), "c")

    sync = mock_graph(monkeypatch, active_db, messages=[{"id": "to-purge", "@removed": {"reason": "deleted"}}])
    graph = configure_mailbox(sync, {"to-purge": "deleteditems", "stay-active": "inbox"})
    assert sync.sync_inbox()["deleted_count"] == 1
    assert email_ids(active_db) == {"stay-active"}
    with sessions() as session:
        assert session.get(Task, purged_task) is None
        assert not session.scalars(select(Reminder).where(Reminder.task_id == purged_task)).all()
        assert not session.scalars(select(ProcessingLog).where(ProcessingLog.email_id == purged.id)).all()
        assert session.get(Task, kept_task) and session.get(Task, other_task)
        assert session.get(Email, other_id) and session.get(Email, kept.id)
        assert session.scalars(select(ProcessingLog).where(ProcessingLog.email_id == kept.id)).one()

    sync.graph_client.get_incremental_delta.return_value = ([], "synthetic-repeat")
    assert sync.sync_inbox()["deleted_count"] == 0
    assert collect(service_for(transport, sync.mailbox), user_id) == []
    assert transport.call_count == 2
    graph.get_inbox_message.assert_not_called()


def test_stale_archive_move_and_later_permanent_deletion_when_no_delta_mentions_it(active_db, monkeypatch):
    store_pending(active_db, message_id="archived")
    sync = mock_graph(monkeypatch, active_db, messages=[{"id": "archived", "@removed": {"reason": "deleted"}}])
    placements = {"archived": "archive"}
    graph = configure_mailbox(sync, placements)
    assert sync.sync_inbox()["deleted_count"] == 0 and email_ids(active_db) == {"archived"}
    sync.graph_client.get_incremental_delta.return_value = ([], "synthetic-repeat")
    placements["archived"] = missing_graph_message()
    assert sync.sync_inbox()["deleted_count"] == 1 and email_ids(active_db) == set()
    graph.get_inbox_message.assert_not_called()


def test_item_not_found_in_organization_can_be_a_move_to_an_online_archive(active_db, monkeypatch):
    email = store_pending(active_db)
    key = email.graph_message_id
    sync = mock_graph(monkeypatch, active_db, messages=[])
    graph = configure_mailbox(sync, {key: missing_graph_message()})
    graph.personal_mailbox = False
    result = sync.sync_inbox()
    assert result["checkpoint_saved"] and result["deferred_ids"] == {key}
    assert result["deleted_count"] == 0 and get_email(active_db).id == email.id
    assert sync.mailbox.locate(key) == UNKNOWN


def test_only_the_verified_recoverable_purges_folder_confirms_deletion(active_db, monkeypatch):
    for key in ("purged", "active", "retained-version"):
        store_pending(active_db, message_id=key)
    sync = mock_graph(monkeypatch, active_db, messages=[])
    graph = configure_mailbox(sync, {
        "purged": "purges", "active": "active-folder-called-purges", "retained-version": "versions",
    })
    result = sync.sync_inbox()
    assert result["deleted_count"] == 1
    assert result["deferred_ids"] == {"retained-version"}
    assert email_ids(active_db) == {"active", "retained-version"}
    graph.get_inbox_message.assert_not_called()


def test_purged_message_can_be_restored_and_processed_once(active_db, monkeypatch):
    previous = store_pending(active_db)
    key = previous.graph_message_id
    sync = mock_graph(monkeypatch, active_db, messages=[])
    placements = {key: "deleteditems"}
    graph = configure_mailbox(sync, placements)
    assert sync.sync_inbox()["deleted_count"] == 1
    placements[key] = "inbox"
    sync.graph_client.get_incremental_delta.return_value = ([{"id": key}], "synthetic-restored")
    assert sync.sync_inbox()["inserted_count"] == 1
    graph.get_inbox_message.assert_called_once_with(key)
    PreprocessingService.preprocess_user(active_db[1])
    transport = Mock(return_value=provider_reply({"tasks": []}))
    service = service_for(transport, sync.mailbox)
    result, = collect(service, active_db[1])
    assert result["email_id"] != previous.id
    assert collect(service, active_db[1]) == []
    transport.assert_called_once()


@pytest.mark.parametrize("status", [403, 404, 429, 503])
def test_unverified_delta_keeps_checkpoint_and_defers_all_extraction_routes(active_db, monkeypatch, status):
    email = store_pending(active_db)
    key = email.graph_message_id
    sync = mock_graph(monkeypatch, active_db)
    graph = configure_mailbox(sync, {key: missing_graph_message("Unknown", status)})
    result = sync.sync_inbox()
    assert not result["checkpoint_saved"] and result["deferred_ids"] == {key}
    assert result["deleted_count"] == 0 and get_email(active_db).status == EmailStatus.PENDING
    with active_db[0]() as session:
        assert session.get(User, email.user_id).delta_link == "synthetic-checkpoint-original"
    graph.get_inbox_message.assert_not_called()
    transport = Mock()
    service = service_for(transport, sync.mailbox)
    assert collect(service, email.user_id, deferred_ids=result["deferred_ids"]) == []
    for options in ({}, {"email_id": email.id}, {"include_history": True}):
        deferred, = collect(service, email.user_id, **options)
        assert deferred["outcome"] == "outlook_deferred" and "source" not in deferred
    transport.assert_not_called()


def test_active_after_stale_batch_deletion_is_preserved_and_delta_can_replay(active_db, monkeypatch):
    email = store_pending(active_db)
    key = email.graph_message_id
    sync = mock_graph(monkeypatch, active_db, messages=[{"id": key, "@removed": {"reason": "deleted"}}])
    configure_mailbox(sync, {key: "inbox"}, batch_overrides={key: (200, {"id": key, "parentFolderId": "deleteditems"})})
    result = sync.sync_inbox()
    assert not result["checkpoint_saved"] and result["deferred_ids"] == {key}
    assert result["deleted_count"] == 0 and get_email(active_db).id == email.id


def test_failed_delete_rolls_back_all_dependents_and_checkpoint(active_db, monkeypatch):
    email = store_pending(active_db)
    with active_db[0].begin() as session:
        task_id = add_dependents(session, email, "d")
    sync = mock_graph(monkeypatch, active_db, messages=[])
    configure_mailbox(sync, {email.graph_message_id: "deleteditems"})
    purge = EmailService.delete_locked_email

    def fail_after_delete(session, row):
        purge(session, row)
        raise RuntimeError("Mock transaction failure")

    monkeypatch.setattr(EmailService, "delete_locked_email", staticmethod(fail_after_delete))
    with pytest.raises(RuntimeError, match="Mock transaction"):
        sync.sync_inbox()
    with active_db[0]() as session:
        assert session.get(Email, email.id) and session.get(Task, task_id)
        assert session.scalars(select(Reminder).where(Reminder.task_id == task_id)).one()
        assert session.get(User, email.user_id).delta_link == "synthetic-checkpoint-original"


@pytest.mark.parametrize("selection", ["automatic", "selected", "historical"])
def test_last_moment_deletion_prevents_outbound_generation(active_db, selection):
    email = store_pending(active_db)
    transport = Mock()
    mailbox = active_mailbox()
    mailbox.locate.return_value = DELETED
    selectors = {
        "automatic": {}, "selected": {"email_id": email.id}, "historical": {"include_history": True},
    }
    result, = collect(service_for(transport, mailbox), email.user_id, **selectors[selection])
    assert result["outcome"] == "deleted" and email_ids(active_db) == set()
    assert "source" not in result and not result["trace"]["attempts"]
    transport.assert_not_called()


@pytest.mark.parametrize("location", [DELETED, UNKNOWN])
def test_graph_is_rechecked_after_pacing_before_a_gemini_retry(active_db, location):
    email = store_pending(active_db)
    mailbox = active_mailbox()
    mailbox.locate.side_effect = [MessageLocation("active"), location]
    transport = Mock(side_effect=errors.ServerError(503, {"error": {"message": "mock temporary failure"}}))
    result, = collect(service_for(transport, mailbox), email.user_id)
    transport.assert_called_once()
    assert len(result["trace"]["attempts"]) == 1 and "source" not in result
    if location == DELETED:
        assert result["outcome"] == "deleted" and email_ids(active_db) == set()
    else:
        assert result["outcome"] == "outlook_deferred" and get_email(active_db).status == EmailStatus.PENDING


def test_an_authenticated_mailbox_mismatch_cannot_touch_a_selected_row(active_db):
    email = store_pending(active_db)
    transport = Mock()
    different = SimpleNamespace(address="unrelated@example.invalid", locate=Mock(return_value=DELETED))
    assert collect(service_for(transport, different), email.user_id, email_id=email.id) == []
    transport.assert_not_called()
    different.locate.assert_not_called()
    assert get_email(active_db).status == EmailStatus.PENDING
