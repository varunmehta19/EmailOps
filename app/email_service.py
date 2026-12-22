"""Outlook email normalization and database persistence."""

import json
from datetime import datetime, timezone

from sqlalchemy import delete, select
from sqlalchemy.dialects.mysql import insert
from sqlalchemy.orm import Session
from app.calendar_wake import wake_calendar

from app.models import Email, EmailStatus, ProcessingLog, Reminder, Task


FILTER_HEADER_NAMES = frozenset({
    "list-unsubscribe",
    "auto-submitted",
    "precedence",
    "x-auto-response-suppress",
    "x-autoreply",
    "x-autorespond",
    "content-type",
    "content-class",
})

PREPROCESSING_SOURCE_FIELDS = frozenset({
    "subject",
    "sender_name",
    "sender_email",
    "to_emails",
    "cc_emails",
    "received_at",
    "body_raw",
    "body_content_type",
    "filter_headers",
    "graph_message_type",
    "has_attachments",
})


class EmailService:
    """Normalize and persist Outlook email messages."""

    @staticmethod
    def delete_locked_email(session: Session, email: Email) -> None:
        """Purge email-owned records in FK order in the caller's transaction."""
        task_scope = (Task.user_id == email.user_id, Task.email_id == email.id)
        task_ids = select(Task.id).where(*task_scope)
        session.execute(delete(Reminder).where(Reminder.task_id.in_(task_ids)))
        deleted_tasks = session.execute(delete(Task).where(*task_scope)).rowcount
        if deleted_tasks:
            wake_calendar(session, email.user_id)
        session.execute(delete(ProcessingLog).where(ProcessingLog.email_id == email.id))
        session.execute(delete(Email).where(Email.id == email.id, Email.user_id == email.user_id))

    @staticmethod
    def normalize_recipients(
        recipients: list | None,
    ) -> str:
        """Serialize recipient email addresses."""

        addresses = []

        for recipient in recipients or []:
            email_address = (
                recipient.get("emailAddress") or {}
            )

            address = email_address.get("address")

            if address:
                addresses.append(address)

        return json.dumps(
            addresses,
            ensure_ascii=False,
        )

    @staticmethod
    def extract_filter_headers(
        headers: list | None,
    ) -> dict | None:
        """Retain only headers relevant to email filtering."""

        if headers is None:
            return None

        filtered_headers = {}

        for header in headers:
            name = (
                header.get("name") or ""
            ).strip().lower()

            if name not in FILTER_HEADER_NAMES:
                continue

            value = header.get("value") or ""

            if name == "list-unsubscribe":
                value = "present"

            filtered_headers.setdefault(
                name,
                [],
            ).append(value)

        return filtered_headers

    @staticmethod
    def normalize_email(
        user_id: int,
        message: dict,
    ) -> dict:
        """Convert a Graph message into database-compatible values."""

        if "@removed" in message:
            raise ValueError(
                "Removed messages cannot be normalized."
            )

        message_id = message.get("id")
        received_at = message.get("receivedDateTime")

        if not message_id or not received_at:
            raise ValueError(
                "Required Microsoft Graph message fields missing."
            )

        received_datetime = datetime.fromisoformat(
            received_at.replace("Z", "+00:00")
        )

        if received_datetime.tzinfo is None:
            raise ValueError(
                "Email received timestamp has no timezone."
            )

        received_datetime = (
            received_datetime
            .astimezone(timezone.utc)
            .replace(tzinfo=None)
        )

        sender = (
            (message.get("from") or {})
            .get("emailAddress") or {}
        )

        body = message.get("body") or {}
        content_type = body.get("contentType")
        attachment_value = message.get("hasAttachments")

        has_attachments = (
            attachment_value
            if isinstance(attachment_value, bool)
            else None
        )

        return {
            "user_id": user_id,
            "graph_message_id": message_id,
            "internet_message_id": message.get(
                "internetMessageId"
            ),
            "conversation_id": message.get(
                "conversationId"
            ),
            "graph_message_type": message.get(
                "@odata.type"
            ),
            "subject": message.get("subject"),
            "sender_name": sender.get("name"),
            "sender_email": sender.get("address"),
            "to_emails": (
                EmailService.normalize_recipients(
                    message.get("toRecipients")
                )
                if "toRecipients" in message
                else None
            ),
            "cc_emails": (
                EmailService.normalize_recipients(
                    message.get("ccRecipients")
                )
                if "ccRecipients" in message
                else None
            ),
            "filter_headers": (
                EmailService.extract_filter_headers(
                    message.get("internetMessageHeaders")
                )
            ),
            "has_attachments": has_attachments,
            "received_at": received_datetime,
            "body_raw": body.get("content"),
            "body_content_type": (
                content_type.lower()
                if content_type
                else None
            ),
            "web_link": message.get("webLink"),
            "status": EmailStatus.PENDING,
        }

    @staticmethod
    def preprocessing_source_changed(
        existing_email: Email,
        values: dict,
    ) -> bool:
        """Detect changes affecting email preprocessing."""

        return any(
            values.get(field) is not None
            and getattr(existing_email, field) != values[field]
            for field in PREPROCESSING_SOURCE_FIELDS
        )

    @staticmethod
    def upsert_email(
        session: Session,
        user_id: int,
        message: dict,
    ) -> tuple[int, bool, bool]:
        """Return record ID, insertion status and whether extraction input changed."""

        values = EmailService.normalize_email(
            user_id,
            message,
        )

        existing_email = session.execute(
            select(Email)
            .where(
                Email.user_id == user_id,
                Email.graph_message_id
                == values["graph_message_id"],
            )
            .with_for_update()
        ).scalar_one_or_none()

        statement = insert(Email).values(**values)

        protected_fields = {
            "user_id",
            "graph_message_id",
            "status",
        }

        update_values = {
            field: statement.inserted[field]
            for field, value in values.items()
            if field not in protected_fields
            and value is not None
        }

        changed = existing_email is not None and EmailService.preprocessing_source_changed(
            existing_email, values,
        )
        if changed:
            update_values["body_clean"] = None
            update_values["classification_flags"] = None

            if (
                existing_email.status in (EmailStatus.PROCESSED, EmailStatus.FAILED)
                or (existing_email.status == EmailStatus.SKIPPED
                    and existing_email.skip_reason == "empty_email")
            ):
                update_values["status"] = EmailStatus.PENDING
                update_values["skip_reason"] = None

        statement = statement.on_duplicate_key_update(
            **update_values
        )

        result = session.execute(statement)

        if existing_email is not None:
            email_id = existing_email.id
            session.expire(existing_email)
            return email_id, False, changed
        return result.lastrowid, True, False
