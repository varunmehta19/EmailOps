"""Apply explicit task changes from a grounded message in the same thread."""

import json
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time

from sqlalchemy import select
from sqlalchemy.orm import Session
from app.calendar_wake import wake_calendar

from app.extraction_deadlines import (
    local_received_date, received_in_ist, resolve_deadline, resolve_deadline_alternatives, resolve_deadline_range,
    special_deadline,
)
from app.extraction_prompt import _read_recipients, build_extraction_prompt
from app.extraction_schemas import TaskExtractionResult
from app.extraction_validation import _messages, _source_clauses
from app.models import Email, Task, TaskStatus, User
from app.task_persistence import _mailbox_aliases
from app.task_timing import refresh_task_priority


_DEADLINE = re.compile(r"(?:the )?(?:new )?deadline for (?P<action>.+?) is now (?P<date>.+)", re.I)
_INSTEAD = re.compile(r"(?:please )?(?P<action>.+?) by (?P<date>.+) instead", re.I)
_URGENCY = re.compile(r"(?:the )?priority for (?P<action>.+?) is now (?P<cue>urgent|no rush)", re.I)
_CANCELLATION = re.compile(
    r"(?:please )?cancel (?:the request to )?(?P<command>.+)|"
    r"(?:the request to )?(?P<statement>.+?) (?:is|was) cancell?ed",
    re.I,
)
_REPEATED_REQUEST = re.compile(r"(?:reminder|as previously requested|same request as below)\s*:\s*(.+)", re.I)


@dataclass(frozen=True, slots=True)
class _Change:
    statement: str
    deadlines: tuple[date, ...] = ()
    urgency: bool | None = None
    cancel: bool = False
    range_start: date | None = None
    due_time: time | None = None


def _action(value: str) -> str:
    return " ".join(value.strip(" \t.!?\"'“”").casefold().split())


def _current_sentences(email: Email, anchor: date | None = None) -> list[str]:
    return [
        sentence.rstrip(".!")
        for message in _messages(email.subject or "", email.body_clean or "", anchor)[1:]
        if message.current
        for _, sentence in _source_clauses(message.text)
        if sentence
    ]


def _directives(sentences: list[str], anchor: date | None, received: datetime | None) -> dict[str, list[_Change]]:
    directives: dict[str, list[_Change]] = defaultdict(list)
    for sentence in sentences:
        if match := _DEADLINE.fullmatch(sentence) or _INSTEAD.fullmatch(sentence):
            phrase = match["date"]
            if special := special_deadline(phrase, phrase, received.date() if received else anchor, received):
                day, clock, _ = special
                if day is not None:
                    directives[_action(match["action"])].append(_Change(sentence, deadlines=(day,), due_time=clock))
                continue
            _, bounds = resolve_deadline_range(phrase, anchor)
            days = resolve_deadline_alternatives(phrase, anchor)
            if not days:
                _, day = resolve_deadline(phrase, anchor)
                days = (day,) if day else ()
            if days:
                directives[_action(match["action"])].append(
                    _Change(sentence, deadlines=days, range_start=bounds[0] if bounds else None)
                )
        elif match := _URGENCY.fullmatch(sentence):
            directives[_action(match["action"])].append(
                _Change(sentence, urgency=match["cue"].casefold() == "urgent")
            )
        elif match := _CANCELLATION.fullmatch(sentence):
            name = match["command"] or match["statement"]
            if not re.search(r"\b(?:if|unless|maybe|might|pending)\b", name, re.I):
                directives[_action(name)].append(_Change(sentence, cancel=True))
    return directives


def _contains_action(sentence: str, evidence: str) -> bool:
    return bool(evidence and re.search(rf"(?<!\w){re.escape(evidence)}(?!\w)", sentence))


def _direct_recipients(email: Email) -> set[str]:
    return {address.strip().casefold() for address in _read_recipients(email.to_emails) or []}


def _remove_restatements(tasks, sentences: list[str], repeated: set[str], possible):
    """Suppress a declared reminder only when the entire original request and action agree."""
    candidates = defaultdict(list)
    for _, original, source in possible:
        if not isinstance(original, dict) or original.get("review_reasons") != []:
            continue
        evidence = original.get("evidence")
        if not isinstance(evidence, dict) or not isinstance(evidence.get("task"), str):
            continue
        for sentence in _current_sentences(source):
            normalized = _action(sentence)
            if normalized in repeated and _contains_action(normalized, _action(evidence["task"])):
                candidates[_action(evidence["task"])].append(original)

    remaining = []
    for task in tasks:
        evidence = _action(task.evidence.task)
        matches = candidates[evidence]
        if (
            len(matches) == 1 and not task.requires_review and not task.assessment.action_location_ambiguous
            and not task.assessment.deadline_unclear
            and sum(_contains_action(_action(sentence), evidence) for sentence in sentences) == 1
        ):
            original = matches[0]
            if (
                _action(task.owner or "") == _action(original.get("owner") or "")
                and list(task.assessment.shared_owners) == original.get("shared_owners")
                and (task.due_date.isoformat() if task.due_date else None) == original.get("due_date")
                and (task.assessment.due_time.isoformat() if task.assessment.due_time is not None else None)
                == original.get("due_time")
                and [day.isoformat() for day in task.assessment.deadline_alternatives]
                == original.get("deadline_alternatives")
                and task.assessment.deadline_unclear == original.get("deadline_unclear")
            ):
                continue
        remaining.append(task)
    return remaining


def reconcile_tasks(
    session: Session, email: Email, result: TaskExtractionResult, *, today: date,
) -> tuple[TaskExtractionResult, int]:
    """Reconcile narrow, explicit directives and release independent actions for creation."""
    if not email.conversation_id or not email.sender_email:
        return result, 0
    recipients = _direct_recipients(email)
    sender = email.sender_email.strip().casefold()
    mailbox = email.user.ms_email.strip().casefold()
    if mailbox != sender and mailbox not in recipients:
        return result, 0
    context = build_extraction_prompt(email, timezone_name=email.user.timezone).email_context
    context = json.loads(context)
    anchor = local_received_date(context)
    sentences = _current_sentences(email, anchor)
    directives = _directives(sentences, anchor, received_in_ist(context))
    repeated = {_action(match[1]) for sentence in sentences if (match := _REPEATED_REQUEST.fullmatch(sentence))}
    if not directives and not repeated:
        return result, 0

    candidates = session.execute(
        select(Task.id, Task.llm_raw, Email).join(Email, (Task.email_id == Email.id) & (Task.user_id == Email.user_id))
        .where(
            Task.user_id == email.user_id, Email.conversation_id == email.conversation_id,
            Email.sender_email == email.sender_email, Email.received_at < email.received_at,
        )
    )
    # Mailbox collations can fold case or accents. Graph conversation IDs are opaque.
    possible = [
        (task_id, original, source) for task_id, original, source in candidates
        if source.conversation_id == email.conversation_id and source.sender_email
        and source.sender_email.strip().casefold() == sender
        and _direct_recipients(source) == recipients
    ]
    if repeated:
        result = TaskExtractionResult(tasks=_remove_restatements(result.tasks, sentences, repeated, possible))
    by_action: dict[str, set[int]] = defaultdict(set)
    for task_id, original, _ in possible:
        if not isinstance(original, dict):
            continue
        evidence = original.get("evidence")
        quote = evidence.get("task") if isinstance(evidence, dict) else None
        for label in (original.get("title"), quote):
            if isinstance(label, str):
                by_action[_action(label)].add(task_id)
    by_task = defaultdict(list)
    for action, changes in directives.items():
        ids = by_action[action]
        if len(ids) == 1:
            by_task[next(iter(ids))].extend((action, change) for change in changes)
    matches = {task_id: changes[0] for task_id, changes in by_task.items() if len(changes) == 1}
    if not matches:
        return result, 0

    # A transaction that may update existing tasks and insert others follows
    # the same user-before-task lock order as reminder generation.
    session.execute(select(User.id).where(User.id == email.user_id).with_for_update()).scalar_one()
    tasks = session.scalars(
        select(Task).where(Task.user_id == email.user_id, Task.id.in_(matches))
        .order_by(Task.id).with_for_update().execution_options(populate_existing=True)
    )
    sources = {task_id: source for task_id, _, source in possible}
    handled = set()
    updated = 0
    for task in tasks:
        action, change = matches[task.id]
        aliases, _ = _mailbox_aliases(sources[task.id], email.user, {})
        owners = [task.owner, *(task.llm_raw.get("shared_owners") or [])]
        if task.owner == task.llm_raw.get("owner"):
            owners.append(task.llm_raw.get("owner_address"))
        if not any(owner and aliases.get(owner.strip().casefold()) == {mailbox} for owner in owners):
            continue
        handled.add(_action(change.statement))
        if sum(_contains_action(_action(sentence), action) for sentence in sentences) == 1:
            handled.add(action)
        if task.status != TaskStatus.PENDING or task.needs_review:
            continue
        field = "status" if change.cancel else "deadline" if change.deadlines else "urgency"
        revisions = dict(task.llm_raw.get("reconciliation_by_field") or {})
        latest = task.llm_raw.get("latest_reconciliation")
        if latest:
            revisions.setdefault(latest["field"], latest)
        received = email.received_at.isoformat()
        prior = revisions.get(field)
        comparisons = (latest,) if change.cancel else (prior, revisions.get("status"))
        if any(entry and entry["received_at"] >= received for entry in comparisons):
            continue
        if change.cancel:
            refresh_task_priority(task, today)
            task.status = TaskStatus.DISMISSED
            task.completed_at = None
        elif change.deadlines and not task.due_date_locked:
            task.due_date = change.deadlines[0]
            task.due_time = change.due_time
            task.deadline_alternatives = (
                [day.isoformat() for day in change.deadlines] if len(change.deadlines) > 1 else None
            )
            task.deadline_unclear = False
        elif change.urgency is not None and not task.priority_locked:
            task.explicit_urgency = change.urgency
            task.explicit_non_urgency = not change.urgency
        else:
            continue
        revisions[field] = {"email_id": email.id, "received_at": received, "field": field}
        if field == "deadline":
            revisions[field]["range_start"] = change.range_start.isoformat() if change.range_start else None
        task.llm_raw = {
            **task.llm_raw,
            "latest_reconciliation": max(revisions.values(), key=lambda item: item["received_at"]),
            "reconciliation_by_field": revisions,
        }
        refresh_task_priority(task, today)
        updated += 1
    remaining = [
        task for task in result.tasks
        if _action(task.evidence.task) not in handled
    ]
    if updated:
        wake_calendar(session, email.user_id)
    return TaskExtractionResult(tasks=remaining), updated
