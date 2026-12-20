
"""Orchestrate Outlook email synchronization and checkpoint persistence."""

from datetime import datetime, timezone

from sqlalchemy import select

from app.database import SessionLocal
from app.email_service import EmailService
from app.graph_client import (
    DeltaSyncExpiredError,
    MicrosoftGraphClient,
)
from app.models import Email, User
from app.outlook_mailbox import GRAPH_FAILURES, OutlookMailbox
from app.user_service import UserService


class SyncService:
    """Coordinate Outlook synchronization with MySQL persistence."""

    def __init__(self, graph_client: MicrosoftGraphClient | None = None):
        self.graph_client = graph_client if graph_client is not None else MicrosoftGraphClient()

    def sync_inbox(self, *, expected_address: str | None = None, ensure_active=None) -> dict:
        """Synchronize Inbox messages and persist the delta checkpoint."""

        if ensure_active is not None:
            ensure_active()
        profile = self.graph_client.get_user_profile()
        if expected_address is not None and UserService.profile_address(profile) != expected_address.casefold():
            raise RuntimeError("The authenticated Outlook mailbox changed.")

        user = UserService.get_or_create_user(profile)
        self.mailbox = OutlookMailbox(self.graph_client, user.ms_email)

        previous_delta_link = user.delta_link

        sync_mode = (
            "incremental"
            if previous_delta_link
            else "initial"
        )

        if previous_delta_link:
            try:
                changes, delta_link = (
                    self.graph_client.get_incremental_delta(
                        previous_delta_link
                    )
                )
            except DeltaSyncExpiredError:
                sync_mode = "recovery"

                changes, delta_link = (
                    self.graph_client.get_initial_delta()
                )
        else:
            changes, delta_link = (
                self.graph_client.get_initial_delta()
            )

        # Read only the keys already owned by this mailbox. Inbox delta cannot
        # report a later deletion of a message that previously moved to Archive.
        with SessionLocal() as session:
            stored_ids = session.scalars(select(Email.graph_message_id).where(Email.user_id == user.id)).all()
        changed_ids = list(dict.fromkeys(message["id"] for message in changes))
        locations = self.mailbox.reconcile(list(dict.fromkeys([*changed_ids, *stored_ids])))
        inserted_ids = []
        updated_count = 0
        deleted_count = 0

        if ensure_active is not None:
            ensure_active()
        with SessionLocal.begin() as session:
            database_user = session.execute(
                select(User)
                .where(User.id == user.id)
                .with_for_update()
            ).scalar_one()

            if database_user.delta_link != previous_delta_link:
                raise RuntimeError(
                    "Synchronization checkpoint changed during "
                    "retrieval. Retry synchronization."
                )

            if changed_ids:
                session.scalars(select(Email.id).where(
                    Email.user_id == user.id, Email.graph_message_id.in_(changed_ids),
                ).order_by(Email.graph_message_id).with_for_update()).all()
            messages, unresolved = self._load_active_changes(changed_ids, locations)
            deleted_ids = [message_id for message_id, location in locations.items() if location.state == "deleted"]
            deferred_ids = {message_id for message_id, location in locations.items() if location.state == "unverified"}
            deferred_ids.update(unresolved)

            for message_id in sorted(set(stored_ids).intersection(deleted_ids)):
                email = session.scalar(select(Email).where(
                    Email.user_id == user.id, Email.graph_message_id == message_id,
                ).with_for_update())
                if email is None:
                    continue
                location = self.mailbox.locate(message_id)
                if location.state == "deleted":
                    EmailService.delete_locked_email(session, email)
                    deleted_count += 1
                elif location.state == "unverified":
                    deferred_ids.add(message_id)
                    if message_id in changed_ids:
                        unresolved.add(message_id)
                elif message_id in changed_ids and location.folder == self.mailbox.inbox:
                    # The message was restored during reconciliation. Replay
                    # its delta on the next run to pick up the latest content.
                    unresolved.add(message_id)
                    deferred_ids.add(message_id)

            for message in messages:

                email_id, inserted, _ = EmailService.upsert_email(
                    session,
                    database_user.id,
                    message,
                )
                if inserted:
                    inserted_ids.append(email_id)
                else:
                    updated_count += 1

            synced_at = datetime.now(timezone.utc)
            if not unresolved:
                database_user.delta_link = delta_link
                database_user.last_sync_at = synced_at.replace(tzinfo=None)

        return {
            "user_id": user.id,
            "sync_mode": sync_mode,
            "received_count": len(changes),
            "processed_count": len(messages),
            "inserted_count": len(inserted_ids),
            "inserted_ids": inserted_ids,
            "updated_count": updated_count,
            "removed_count": sum("@removed" in message for message in changes),
            "deleted_count": deleted_count,
            "excluded_deleted_count": len(set(changed_ids).intersection(deleted_ids).difference(stored_ids)),
            "deferred_ids": deferred_ids,
            "checkpoint_saved": not unresolved,
            "graph_pages": getattr(self.graph_client, "delta_pages_processed", None),
            "synced_at": synced_at.isoformat(),
        }

    def _load_active_changes(self, changed_ids, locations):
        """Fetch bodies only for changes verified to still be in the Inbox."""
        messages, unresolved = [], set()
        for message_id in changed_ids:
            location = locations[message_id]
            if location.state == "unverified":
                unresolved.add(message_id)
                continue
            if location.state != "active" or location.folder != self.mailbox.inbox:
                continue
            try:
                message = self.graph_client.get_inbox_message(message_id)
                if message.get("id") == message_id and message.get("parentFolderId") == self.mailbox.inbox:
                    messages.append(message)
                    continue
            except GRAPH_FAILURES:
                pass
            location = locations[message_id] = self.mailbox.locate(message_id)
            if location.state == "unverified" or (
                location.state == "active" and location.folder == self.mailbox.inbox
            ):
                unresolved.add(message_id)
        return messages, unresolved
