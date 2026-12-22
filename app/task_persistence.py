"""Persist validated, mailbox-scoped personal tasks."""

import json
import re
from collections import Counter, defaultdict
from datetime import date
from hashlib import sha256
from unicodedata import normalize

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.calendar_wake import wake_calendar
from app.email_filter import is_calendar_message
from app.extraction_prompt import _read_recipients
from app.extraction_schemas import ExtractedTask, TaskExtractionResult
from app.models import Email, EmailStatus, Task, TaskStatus, User
from app.task_timing import ist_now, refresh_task_priority


def _key(value: str) -> str:
    return normalize("NFKC", value).strip().casefold()


def _mailbox_aliases(
    email: Email, mailbox: User, recipient_names: dict[str, str],
) -> tuple[dict[str, set[str]], set[str]]:
    to = {_key(address) for address in _read_recipients(email.to_emails) or []}
    cc = {_key(address) for address in _read_recipients(email.cc_emails) or []}
    own_address = _key(mailbox.ms_email)
    sender = _key(email.sender_email or "")
    aliases: dict[str, set[str]] = defaultdict(set)
    for address in (to | cc | {sender, own_address}) - {""}:
        aliases[address].add(address)
    names = [
        (own_address, mailbox.display_name),
        (sender, email.sender_name),
        *((_key(address), name) for address, name in recipient_names.items()),
    ]
    for address, name in names:
        if name and address in aliases:
            parts = _key(name).split()
            if parts:
                aliases[" ".join(parts)].add(address)
                aliases[parts[0]].add(address)
    return aliases, to | {sender}


def _review_reasons(
    task: ExtractedTask, mailbox_address: str, directed_to: set[str],
    aliases: dict[str, set[str]], mailbox_name: str | None,
) -> list[str] | None:
    """Return reasons for eligible tasks or None for work outside the mailbox."""
    assessment = task.assessment
    if not assessment.action_grounded:
        return None
    owner = assessment.owner_address or task.owner
    names = assessment.shared_owners or ((owner,) if owner else ())
    ownership = [aliases.get(_key(name), set()) for name in names]
    if any(addresses == {mailbox_address} for addresses in ownership):
        return list(assessment.review_reasons)
    if ownership and all(len(addresses) == 1 for addresses in ownership):
        return None
    if (assessment.explicit_assignment and not assessment.shared_owners
            and not assessment.review_reasons and task.owner and mailbox_name
            and not any(ownership)):
        # A grounded named assignment can identify someone outside the email.
        # Keep possible mailbox aliases (including partial names) for review.
        assignee = set(re.findall(r"[^\W_]+", _key(task.owner)))
        mailbox_tokens = set(re.findall(r"[^\W_]+", _key(mailbox_name)))
        mailbox_tokens.update(re.findall(r"[^\W_]+", mailbox_address.partition("@")[0]))
        if assignee and assignee.isdisjoint(mailbox_tokens):
            return None
    if mailbox_address not in directed_to and not any(mailbox_address in addresses for addresses in ownership):
        return None
    reasons = list(assessment.review_reasons)
    reason = "The connected mailbox's ownership could not be confirmed."
    if not reasons or task.owner is not None:
        reasons.append(reason)
    return reasons


def _digest(identity: list) -> str:
    payload = json.dumps(identity, ensure_ascii=False, separators=(",", ":"))
    return sha256(payload.encode("utf-8")).hexdigest()


def _email_identity(email: Email) -> str:
    message_id = (email.internet_message_id or "").strip()
    if (
        message_id.startswith("<") and message_id.endswith(">") and "@" in message_id
        and email.sender_email and email.body_raw is not None
    ):
        # A matching thread or subject alone does not establish that two emails are copies.
        return _digest([
            email.user_id, "message-copy", message_id, _key(email.sender_email),
            email.received_at.isoformat(), email.subject, email.body_raw, email.body_clean,
            email.to_emails, email.cc_emails,
        ])
    return _digest([email.user_id, "stored-email", email.id])


def _reserve_task(session: Session, task: Task) -> bool:
    """Treat only a collision on the task identity as a replay."""
    try:
        with session.begin_nested():
            session.add(task)
            session.flush()
    except IntegrityError as error:
        if error.orig.args[0] != 1062 or "uq_tasks_dedupe_hash" not in str(error.orig):
            raise
        return False
    return True


def persist_personal_tasks(
    session: Session, email: Email, result: TaskExtractionResult, *,
    mailbox_address: str, recipient_names: dict[str, str], today: date | None = None,
) -> int:
    """Add eligible tasks to the locked email's transaction."""
    mailbox = session.get(User, email.user_id)
    if mailbox is None or _key(mailbox.ms_email) != _key(mailbox_address):
        raise ValueError("Task source does not belong to the connected mailbox.")
    if email.status not in (EmailStatus.PENDING, EmailStatus.FAILED):
        raise ValueError("Task source is no longer eligible for extraction.")
    aliases, directed_to = _mailbox_aliases(email, mailbox, recipient_names)
    today = today if today is not None else ist_now().date()
    originals = session.scalars(select(Task.llm_raw).where(
        Task.email_id == email.id, Task.user_id == email.user_id,
    ))
    known_actions = {
        original.get("source_action") for original in originals
        if isinstance(original, dict) and isinstance(original.get("source_action"), str)
    }
    email_identity = _email_identity(email)
    occurrences: Counter[str] = Counter()
    count = 0
    eligible_added = False
    for extracted in result.tasks:
        reasons = _review_reasons(extracted, _key(mailbox_address), directed_to, aliases, mailbox.display_name)
        if reasons is None:
            continue
        assessment = extracted.assessment
        action = " ".join(_key(extracted.evidence.task).strip(" .!?").split())
        if assessment.action_location_ambiguous:
            occurrences[action] += 1
        source_action = _digest([action, occurrences[action]])
        if source_action in known_actions:
            continue
        original = extracted.model_dump(mode="json")
        original.update(
            deadline_alternatives=[day.isoformat() for day in assessment.deadline_alternatives],
            deadline_range_start=(assessment.deadline_range_start.isoformat()
                                  if assessment.deadline_range_start else None),
            deadline_unclear=assessment.deadline_unclear,
            due_time=assessment.due_time.isoformat() if assessment.due_time is not None else None,
            explicit_urgency=assessment.explicit_urgency,
            explicit_non_urgency=assessment.explicit_non_urgency,
            shared_owners=list(assessment.shared_owners),
            owner_address=assessment.owner_address,
            explicit_assignment=assessment.explicit_assignment,
            review_reasons=reasons,
            source_action=source_action,
        )
        task = Task(
            user_id=email.user_id,
            email_id=email.id,
            title=extracted.title,
            status=TaskStatus.PENDING,
            owner=extracted.owner or (mailbox.ms_email if not reasons else None),
            source="llm",
            due_date=extracted.due_date,
            due_time=assessment.due_time,
            deadline_alternatives=original["deadline_alternatives"] or None,
            deadline_unclear=assessment.deadline_unclear,
            extracted_priority=extracted.priority,
            priority=extracted.priority,
            explicit_urgency=assessment.explicit_urgency,
            explicit_non_urgency=assessment.explicit_non_urgency,
            needs_review=bool(reasons),
            review_reasons=reasons or None,
            dedupe_hash=_digest([email_identity, source_action]),
            llm_raw=original,
        )
        refresh_task_priority(task, today)
        if _reserve_task(session, task):
            count += 1
            eligible_added |= (
                not reasons and task.due_date is not None and not task.deadline_unclear
                and not task.deadline_alternatives and not is_calendar_message(email.graph_message_type)
                and "calendar_message" not in (email.classification_flags or ())
            )
        known_actions.add(source_action)
    if eligible_added:
        wake_calendar(session, email.user_id)
    return count
