
"""Orchestrate Outlook email synchronization and checkpoint persistence."""

from datetime import datetime, timezone

from sqlalchemy import select

from app.database import SessionLocal
from app.email_service import EmailService
from app.graph_client import (
    DeltaSyncExpiredError,
    MicrosoftGraphClient,
)
from app.models import User
from app.user_service import UserService


class SyncService:
    """Coordinate Outlook synchronization with MySQL persistence."""

    def __init__(self):
        self.graph_client = MicrosoftGraphClient()

    def sync_inbox(self) -> dict:
        """Synchronize Inbox messages and persist the delta checkpoint."""

        profile = self.graph_client.get_user_profile()

        user = UserService.get_or_create_user(profile)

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

        processed_count = 0
        removed_count = 0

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

            for message in changes:
                if "@removed" in message:
                    removed_count += 1
                    continue

                EmailService.upsert_email(
                    session,
                    database_user.id,
                    message,
                )

                processed_count += 1

            synced_at = datetime.now(timezone.utc)

            database_user.delta_link = delta_link
            database_user.last_sync_at = synced_at.replace(
                tzinfo=None
            )

        return {
            "user_id": user.id,
            "sync_mode": sync_mode,
            "received_count": len(changes),
            "processed_count": processed_count,
            "removed_count": removed_count,
            "synced_at": synced_at.isoformat(),
        }
