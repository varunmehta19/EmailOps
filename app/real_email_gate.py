"""Prepare eligible persisted Outlook content for the configured real-email path."""

import json
import os
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.extraction_prompt import build_extraction_prompt
from app.models import Email, EmailStatus, User


_SECRET_PATTERN = re.compile(
    r"AIza[A-Za-z0-9_-]{35}|AKIA[A-Z0-9]{16}|gh[pousr]_[A-Za-z0-9]{20,}|"
    r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----|"
    r"(?i:bearer\s+[A-Za-z0-9._~+/=-]{20,})|"
    r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"
)
_SECRET_ENV_KEYS = (
    "GEMINI_API_KEY", "GOOGLE_API_KEY", "DB_PASSWORD", "MICROSOFT_CLIENT_SECRET",
    "MICROSOFT_ACCESS_TOKEN", "MICROSOFT_REFRESH_TOKEN",
)
EXTRACTABLE_STATUSES = (EmailStatus.PENDING, EmailStatus.FAILED)


class RealEmailExtractionError(ValueError):
    """A sanitized reason for refusing persisted Outlook content."""


class RealEmailExtractionDisabled(RealEmailExtractionError):
    """The real-email configuration does not authorize an outbound request."""


class OutlookMessageUnavailable(RealEmailExtractionError):
    """A message was deleted or its current location could not be confirmed."""

    def __init__(self, state: str):
        super().__init__("Outlook message location does not permit extraction.")
        self.state = state


def real_email_extraction_enabled() -> bool:
    """Only an explicit true value enables real-email extraction."""
    return os.getenv("ENABLE_REAL_EMAIL_EXTRACTION", "").strip().casefold() == "true"


def require_real_email_extraction() -> None:
    if not real_email_extraction_enabled():
        raise RealEmailExtractionDisabled("Real-email extraction is disabled.")


def contains_application_secret(value: object) -> bool:
    if isinstance(value, dict):
        return any(contains_application_secret(item) for item in value.values())
    if isinstance(value, list):
        return any(contains_application_secret(item) for item in value)
    if not isinstance(value, str):
        return False
    return bool(_SECRET_PATTERN.search(value)) or any(
        secret and secret in value
        for key in _SECRET_ENV_KEYS
        if (secret := os.getenv(key))
    )


def load_real_email_context(session: Session, user_id: int, email_id: int, *, mailbox_address: str) -> str:
    """Build context from an eligible mailbox row held for extraction."""
    require_real_email_extraction()
    email = session.scalar(select(Email).where(
        Email.id == email_id, Email.user_id == user_id,
        Email.status.in_(EXTRACTABLE_STATUSES),
        Email.classification_flags.is_not(None), Email.body_clean.is_not(None),
    ).with_for_update())
    if email is None or not email.graph_message_id or email.skip_reason is not None:
        raise RealEmailExtractionError("No eligible persisted Outlook email for this mailbox.")
    user = session.get(User, user_id)
    if user is None or user.ms_email != mailbox_address:
        raise RealEmailExtractionError("No connected mailbox for this Outlook email.")
    context = build_extraction_prompt(email, timezone_name=user.timezone).email_context
    # Check unescaped content as well as the actual serialization.
    if contains_application_secret(context) or contains_application_secret(json.loads(context)):
        raise RealEmailExtractionError("Email context contains a possible application credential.")
    return context
