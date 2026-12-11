"""Validate extracted evidence and resolve narrowly supported deadlines locally."""

import json
import re
from datetime import date, datetime, timedelta
from unicodedata import normalize
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.extraction_schemas import ExtractedTask, TaskExtractionResult


_QUOTE_START = "[Quoted content]"
_QUOTE_END = "[End quoted content]"
_SENT_HEADER = re.compile(r"Sent: (.+) at (\d{2}:\d{2}) ([A-Za-z_]+/[A-Za-z_]+)")
_DAYS = re.compile(r"in ([0-9]{1,2}) days?")
_OTHER_DATE_CUE = re.compile(
    r"\d|\b(?:before|after|yesterday|today|tomorrow|UTC|GMT|not|or|unless|"
    r"Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\b|"
    r"\b[A-Za-z_]+/[A-Za-z_]+\b|[;!?]|\.(?=\s|$)",
    re.IGNORECASE,
)


def _local_received_date(email: dict) -> date | None:
    try:
        utc = datetime.fromisoformat(email["received_at_utc"])
        local = datetime.fromisoformat(email["received_at_local"])
        zone = ZoneInfo(email["timezone"])
        if utc.utcoffset() is None or local.utcoffset() is None:
            return None
        return local.date() if local.isoformat() == utc.astimezone(zone).isoformat() else None
    except (KeyError, TypeError, ValueError, ZoneInfoNotFoundError, OverflowError):
        return None


def _quoted_date(header: str) -> date | None:
    match = _SENT_HEADER.fullmatch(header)
    if not match:
        return None
    try:
        ZoneInfo(match[3])
    except (ValueError, ZoneInfoNotFoundError):
        return None
    for pattern in ("%d %B %Y %H:%M", "%B %d, %Y %H:%M"):
        try:
            return datetime.strptime(f"{match[1]} {match[2]}", pattern).date()
        except ValueError:
            continue
    return None


def _relative_deadline(
    email: dict, subject: str, body: str, task: ExtractedTask
) -> tuple[bool, date | None]:
    phrase = task.evidence.deadline
    quote = task.evidence.task
    if not phrase or body.count(quote) + subject.count(quote) != 1 or quote not in body:
        return False, None

    relative = phrase.casefold().removeprefix("by ")
    offsets = {"today": 0, "tomorrow": 1, "in two days": 2}
    offset = offsets.get(relative)
    if offset is None:
        match = _DAYS.fullmatch(relative)
        if not match:
            return False, None
        offset = int(match[1])

    index = body.index(quote)
    start = body.rfind("\n", 0, index) + 1
    end = body.find("\n", index)
    end = len(body) if end == -1 else end
    line = body[start:end]
    if index + len(quote) > end or phrase not in line:
        return False, None
    suffix = re.search(r"\b" + re.escape(relative) + r"[.]?\s*$", line, re.IGNORECASE)
    if not suffix or _OTHER_DATE_CUE.search(line[:suffix.start()]):
        return False, None

    if "\n" not in body:
        anchor = _local_received_date(email)
    elif body.count(_QUOTE_START) == body.count(_QUOTE_END) == 1:
        quote_start = body.index(_QUOTE_START) + len(_QUOTE_START)
        quote_end = body.index(_QUOTE_END)
        if not quote_start <= start <= end <= quote_end or body[end:quote_end].strip():
            return False, None
        header = body[quote_start:start].strip()
        anchor = _quoted_date(header)
        if header and anchor is None:
            return False, None
    else:
        return False, None

    try:
        return True, anchor + timedelta(days=offset) if anchor else None
    except OverflowError:
        return False, None


def _owner_key(value: str) -> str:
    return normalize("NFKC", value).strip().casefold()


def _owner_metadata(email: dict) -> tuple[tuple[str, ...], tuple[str, ...]]:
    sender = email.get("sender")
    sender = sender if isinstance(sender, dict) else {}
    identity = tuple(
        value.strip()
        for value in (sender.get("name"), sender.get("email"))
        if isinstance(value, str) and value.strip()
    )
    recipients = tuple(
        address.strip()
        for field in ("to", "cc")
        for address in (email[field] if isinstance(email.get(field), list) else [])
        if isinstance(address, str) and address.strip()
    )
    return identity, recipients


def _normalize_owner(
    owner: str | None,
    evidence: str | None,
    identity: tuple[str, ...],
    recipients: tuple[str, ...],
) -> str | None:
    if owner is None:
        return None
    key = _owner_key(owner)
    if len(identity) == 2 and evidence in identity and key in {_owner_key(v) for v in identity}:
        return evidence if len(evidence) <= 255 else owner
    matches = {value for value in (*identity, *recipients) if key == _owner_key(value)}
    if len(matches) == 1:
        match = next(iter(matches))
        if len(match) <= 255:
            return match
    return owner


def validate_extraction(
    result: TaskExtractionResult, email_context: str
) -> TaskExtractionResult:
    """Keep task discovery intact and flag evidence the email cannot support."""
    email = json.loads(email_context)
    subject = email.get("subject") or ""
    body = email.get("body") or ""
    subject = subject if isinstance(subject, str) else ""
    body = body if isinstance(body, str) else ""
    identity, recipients = _owner_metadata(email)
    source = (subject, body)
    metadata = (*identity, *recipients)
    tasks = []
    for task in result.tasks:
        evidence = task.evidence
        unsupported = any(
            quote is not None and not any(quote in text for text in source)
            for quote in (evidence.task, evidence.deadline, evidence.priority)
        )
        if evidence.owner is not None:
            unsupported |= (
                evidence.owner not in metadata and not any(evidence.owner in text for text in source)
            )
        resolved, day = _relative_deadline(email, subject, body, task)
        due_date = day if resolved else task.due_date
        tasks.append(task.model_copy(update={
            "owner": _normalize_owner(task.owner, evidence.owner, identity, recipients),
            "due_date": due_date,
            "requires_review": (
                task.requires_review or unsupported or (bool(evidence.deadline) and due_date is None)
            ),
        }))
    return TaskExtractionResult(tasks=tasks)
