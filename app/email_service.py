
"""Outlook email normalization and database persistence."""

import json
from datetime import datetime, timezone

from sqlalchemy.dialects.mysql import insert
from sqlalchemy.orm import Session

from app.models import Email, EmailStatus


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


class EmailService:
    """Normalize and persist Outlook email messages."""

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
    def upsert_email(
        session: Session,
        user_id: int,
        message: dict,
    ) -> None:
        """Insert or update an email without resetting processing state."""

        values = EmailService.normalize_email(
            user_id,
            message,
        )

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

        statement = statement.on_duplicate_key_update(
            **update_values
        )

        session.execute(statement)
