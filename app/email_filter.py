"""Classify emails without prematurely rejecting actionable content."""

import re
from dataclasses import dataclass


SHORT_EMAIL_WORD_THRESHOLD = 20

AUTOMATED_SENDER_PATTERN = re.compile(
    r"(?:^|[._+\-])"
    r"(?:no[._\-]?reply|do[._\-]?not[._\-]?reply|"
    r"notifications|mailer[._\-]?daemon)"
    r"(?:$|[._+\-\d])",
    re.IGNORECASE,
)

AUTOMATIC_REPLY_SUBJECT_PATTERN = re.compile(
    r"^\s*(?:automatic reply|auto[ -]?reply|"
    r"out of office)\s*(?::|$)",
    re.IGNORECASE,
)

CALENDAR_MESSAGE_TYPES = frozenset(
    {
        "eventmessage",
        "eventmessagerequest",
        "eventmessageresponse",
    }
)


@dataclass(frozen=True, slots=True)
class FilterResult:
    """Represent email eligibility and classification signals."""

    should_skip: bool
    skip_reason: str | None = None
    flags: tuple[str, ...] = ()


def normalize_headers(
    headers: list[dict[str, str]] | None,
) -> dict[str, str]:
    """Normalize Microsoft Graph message headers."""
    normalized = {}

    for header in headers or []:
        name = header.get("name", "").strip().lower()
        value = header.get("value", "").strip()

        if name:
            normalized[name] = value

    return normalized


def is_automated_sender(sender_email: str | None) -> bool:
    """Identify common automated sender addresses."""
    if not sender_email:
        return False

    local_part = sender_email.strip().lower().split("@", 1)[0]

    return bool(AUTOMATED_SENDER_PATTERN.search(local_part))


def is_newsletter(headers: dict[str, str]) -> bool:
    """Identify potential mailing-list messages."""
    return "list-unsubscribe" in headers


def is_automatic_reply(
    subject: str | None,
    headers: dict[str, str],
) -> bool:
    """Identify potential automatic replies."""
    auto_submitted = headers.get(
        "auto-submitted", ""
    ).lower().split(";", 1)[0].strip()

    if auto_submitted == "auto-replied":
        return True

    if any(
        header in headers
        for header in ("x-autoreply", "x-autorespond")
    ):
        return True

    return bool(
        AUTOMATIC_REPLY_SUBJECT_PATTERN.match(subject or "")
    )


def is_automatically_generated(
    headers: dict[str, str],
) -> bool:
    """Identify automatically generated notifications."""
    auto_submitted = headers.get(
        "auto-submitted", ""
    ).lower().split(";", 1)[0].strip()

    return auto_submitted in {
        "auto-generated",
        "auto-notified",
    }


def is_calendar_message(message_type: str | None) -> bool:
    """Identify Microsoft Graph calendar-related messages."""
    if not message_type:
        return False

    normalized_type = (
        message_type.strip()
        .lower()
        .lstrip("#")
        .rsplit(".", 1)[-1]
    )

    return normalized_type in CALENDAR_MESSAGE_TYPES


def count_words(text: str) -> int:
    """Count whitespace-separated words."""
    return len(text.split())


def filter_email(
    *,
    sender_email: str | None,
    subject: str | None,
    cleaned_body: str | None,
    headers: list[dict[str, str]] | None = None,
    message_type: str | None = None,
    has_attachments: bool = False,
) -> FilterResult:
    """Classify an email while preserving potential actionable content."""
    normalized_headers = normalize_headers(headers)

    subject_text = (subject or "").strip()
    body_text = (cleaned_body or "").strip()

    flags: list[str] = []

    if is_automated_sender(sender_email):
        flags.append("automated_sender")

    if is_newsletter(normalized_headers):
        flags.append("newsletter")

    if is_automatic_reply(subject, normalized_headers):
        flags.append("automatic_reply")

    if is_automatically_generated(normalized_headers):
        flags.append("automatically_generated")

    if is_calendar_message(message_type):
        flags.append("calendar_message")

    if has_attachments:
        flags.append("has_attachments")

    if not subject_text:
        flags.append("empty_subject")

    if not body_text:
        flags.append("empty_body")
    elif count_words(body_text) < SHORT_EMAIL_WORD_THRESHOLD:
        flags.append("short_body")

    if not subject_text and not body_text and not has_attachments:
        return FilterResult(
            should_skip=True,
            skip_reason="empty_email",
            flags=tuple(flags),
        )

    return FilterResult(
        should_skip=False,
        flags=tuple(flags),
    )
