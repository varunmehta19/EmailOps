"""Validate extraction fields against task-specific source text."""

import json
import re
from dataclasses import dataclass
from datetime import date, datetime, time
from email.utils import parseaddr
from unicodedata import normalize

from app.extraction_deadlines import (
    continues_written_date, local_received_date, quoted_date, quoted_timestamp, received_in_ist, resolve_deadline,
    resolve_deadline_alternatives, resolve_deadline_range, special_deadline, written_year_suffix,
)
from app.extraction_ownership import (
    Ownership, list_request, ownership_explains_review, resolve_owner, scope_owner_clause,
    shared_owners, without_list_marker,
)
from app.extraction_schemas import ExtractedTask, Priority, TaskAssessment, TaskExtractionResult


_QUOTE_START = "[Quoted content]"
_QUOTE_END = "[End quoted content]"
_THREAD_HEADER = re.compile(r"(?im)^From:[^\n]*\nSent:[^\n]*\n(?:To|Subject):")
_OTHER_QUOTE = re.compile(r"(?i)^\s*(?:>|On .+ wrote:|[- ]*(?:Original Message|Forwarded message)\b)")
_UNITS = re.compile(r"(?<![aApP]\.[mM]\.)(?<=[.!?;])\s+|\n+")
_CANCELLED = re.compile(
    r"\[Struck-through content\]|\b(?:was cancelled|was canceled|"
    r"cancel the (?:earlier|previous)|disregard the (?:earlier|previous)|"
    r"no longer (?:need|required)|already completed)\b", re.I,
)
_DATE_CONFLICT = re.compile(
    r"\b(?:today|tomorrow|yesterday|eod|no later than|on or before|"
    r"(?:before|after|not|or|unless)\s*$|\b(?:UTC|GMT|[A-Za-z_]+/[A-Za-z_]+)\b|"
    r"in \d+ days?|\d{1,4}[/-]\d{1,2}|"
    r"(?:by|on|until|before|after)\s+(?:\d|Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday))",
    re.I,
)
_URL = re.compile(r"https?://[^\s)>]+", re.I)
_DETACHED_DEADLINE = re.compile(
    r"^(?:the |its |this )?(?:deadline\b|"
    r"(?:\d{1,2} [a-z]+(?: \d{4})?|[a-z]+ \d{1,2}(?:,? \d{4})?) deadline "
    r"(?:stays in place|still applies)\b)", re.I,
)
_CARRIES_HISTORY = re.compile(
    r"\b(?:still (?:outstanding|open)|(?:original|earlier) deadline (?:still applies|stays in place)|"
    r"(?:handle|take care of) (?:the )?request (?:in this forward|below)|take over)\b", re.I,
)
_WEEKDAY_PREFIX = re.compile(r"\b(?:by |on )?(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),\s+$", re.I)
_TIMED_DATE = re.compile(r"\b\d{1,2}:\d{2} [\w/ +:-]+ on (.+)$", re.I)
_NO_DATE = re.compile(r"(?:no deadline|no due date|whenever you have time|when you (?:get|have) time)[.!]?", re.I)
_LOW = re.compile(r"\b(?:low priority|no rush|not urgent|not a priority|no urgency|whenever you have time|when you (?:get|have) time|when convenient)\b", re.I)
_HIGH = re.compile(r"\b(?:high priority|urgent(?:ly)?|asap|as soon as possible|immediately|without delay|right away|eod|blocking)\b", re.I)
_STANDALONE_CUE = re.compile(r"^(?:this is |it is |there is |priority:\s*)?(?:high priority|urgent|low priority|no rush|not urgent)(?:[.!?]|\s+(?:as|because)\b|$)", re.I)
_CONDITIONAL = re.compile(r"\b(?:if|unless|provided that|only when)\b", re.I)
_LIST_CONDITION = re.compile(r"\b(?:once|subject to|depending on|pending approval)\b", re.I)
_RENEWS_ORIGINAL = re.compile(r"\b(?:still (?:outstanding|open)|the original assignments? still (?:apply|applies)|"
                              r"please proceed with (?:the )?(?:original )?(?:requests?|assignments?) below)\b", re.I)


@dataclass(frozen=True, slots=True)
class _Message:
    text: str
    anchor: date | None
    current: bool
    author: tuple[str, str] | None = None
    received: datetime | None = None


@dataclass(frozen=True, slots=True)
class _Deadline:
    day: date | None = None
    established: bool = False
    unclear: bool = False
    alternatives: tuple[date, ...] = ()
    range_start: date | None = None
    due_time: time | None = None
    evidence: str | None = None


def _messages(subject: str, body: str, local: date | None, received: datetime | None = None) -> list[_Message]:
    messages = [_Message(subject, local, True, received=received)]
    lines = body.splitlines()
    current = True
    anchor = local
    stamp = received
    author = None
    chunk: list[str] = []

    def flush():
        if chunk:
            messages.append(_Message("\n".join(chunk), anchor, current, author, stamp))
            chunk.clear()

    # Keep an unmarked forward from borrowing the receiving message's date.
    if re.match(r"^\s*(?:fw|fwd):", subject, re.I) and _QUOTE_START not in body and not _THREAD_HEADER.search(body):
        current, anchor, stamp = False, None, None
    depth = 0
    for index, line in enumerate(lines):
        marker = line.strip()
        if marker == _QUOTE_START or marker == _QUOTE_END:
            flush()
            depth += 1 if marker == _QUOTE_START else -1
            current, anchor = depth == 0, local if depth == 0 else None
            stamp = received if current else None
            author = None
        elif _THREAD_HEADER.match("\n".join(lines[index:index + 3])):
            flush()
            current, anchor, stamp = False, None, None
            name, address = parseaddr(line.partition(":")[2])
            owner = name or address
            author = (owner, line) if "@" in address and owner and len(owner) <= 255 else None
            chunk.append(line)
        elif _OTHER_QUOTE.match(line):
            flush()
            current, anchor, author, stamp = False, None, None, None
            chunk.append(line)
        elif not current and marker.casefold().startswith("sent:"):
            flush()
            anchor = quoted_date(marker)
            stamp = quoted_timestamp(marker)
        else:
            chunk.append(line)
    flush()
    return messages


def _source_clauses(text: str):
    start = 0
    for boundary in _UNITS.finditer(text):
        if not continues_written_date(text, boundary.start()):
            yield boundary.start(), text[start:boundary.start()].strip()
            start = boundary.end()
    yield len(text), text[start:].strip()


def _source_clause(text: str, position: int) -> tuple[str, str]:
    clauses = _source_clauses(text)
    for stop, clause in clauses:
        if stop >= position:
            return clause, next(clauses, (0, ""))[1]
    return "", ""


def _task_source(task: ExtractedTask, messages: list[_Message]) -> tuple[_Message | None, str, str, str, int]:
    quote = task.evidence.task
    hits = [(message, match) for message in messages
            for match in re.finditer(re.escape(quote), message.text)]
    if not hits:
        hits = [(message, match) for message in messages
                for match in re.finditer(re.escape(quote), message.text, re.I)]
    if len(hits) != 1:
        return None, "", "", quote, 0
    message, match = hits[0]
    clause, following = _source_clause(message.text, match.start())
    return message, clause, following, match[0], match.start()


def _date_for_task(
    task: ExtractedTask, message: _Message | None, clause: str, following: str,
    messages: list[_Message], only_task: bool,
) -> _Deadline:
    """Identify a task's grounded effective date and any complete alternatives."""
    phrase = task.evidence.deadline
    if message is None or _CANCELLED.search(clause):
        return _Deadline(unclear=bool(phrase))
    if not phrase:
        context = clause
        if _STANDALONE_CUE.match(following) and _LOW.search(following):
            context += " " + following
        special = special_deadline(_URL.sub("", context), None,
                                   message.received.date() if message.received else message.anchor, message.received)
        if special is None:
            return _Deadline()
        day, clock, quote = special
        return _Deadline(day, established=day is not None, unclear=day is None,
                         due_time=clock, evidence=quote or None)
    date_clause = clause
    anchor = message.anchor
    received = message.received
    if phrase not in date_clause and message.current:
        detached = [following]
        if only_task and message is messages[0] and len(messages) == 2 and messages[1].current:
            detached.append(messages[1].text.strip())
        date_clause = next((part for part in detached if phrase in part and _DETACHED_DEADLINE.match(part)), "")
    if phrase not in date_clause and only_task and any(
        part.current and _CARRIES_HISTORY.search(part.text) for part in messages[1:]
    ):
        history = [
            (part, hit) for part in messages if part.current != message.current
            for hit in re.finditer(re.escape(phrase), part.text)
        ]
        if len(history) == 1:
            part, hit = history[0]
            date_clause, _ = _source_clause(part.text, hit.start())
            anchor = part.anchor
            received = part.received
    if phrase not in date_clause or date_clause.count(phrase) != 1:
        return _Deadline(unclear=True)
    if _CANCELLED.search(date_clause):
        return _Deadline(unclear=True)
    special = special_deadline(_URL.sub("", date_clause), phrase,
                               received.date() if received else anchor, received)
    if special is not None:
        day, clock, quote = special
        # A provider-supplied date without support still warrants review.
        return _Deadline(day, established=day is not None, unclear=day is None and bool(quote or task.due_date),
                         due_time=clock, evidence=quote or None)
    start = date_clause.index(phrase)
    end = start + len(phrase)
    before, after = date_clause[:start], date_clause[end:]
    year = written_year_suffix(phrase, after)
    expression = phrase + year
    after = after[len(year):]
    range_prefix = re.search(r"\b(from|between)\s+$", before, re.I)
    range_suffix = re.match(r"\s+(?:to|through|[–—]|and)\s+.+$", after, re.I)
    if range_prefix and range_suffix:
        expression = range_prefix[0] + expression + range_suffix[0]
        before = before[:range_prefix.start()]
        after = ""
    elif range_prefix and re.search(r"\s+(?:to|through|and)\s+", phrase, re.I):
        expression = range_prefix[0] + expression
        before = before[:range_prefix.start()]
    elif range_suffix and resolve_deadline(expression + range_suffix[0], anchor)[0]:
        expression += range_suffix[0]
        after = ""
    elif re.match(r"\s+(?:through|[–—])\s+", after, re.I) or (
        range_prefix and re.match(r"\s+(?:to|and)\b", after, re.I)
    ):
        # Never adopt a partial range endpoint as the deadline.
        return _Deadline(unclear=True)
    if re.search(r"\bby\s+$", before, re.I) and expression.casefold().startswith("between "):
        return _Deadline(unclear=True)
    if weekday := _WEEKDAY_PREFIX.search(before):
        expression = weekday[0] + expression
        before = before[:weekday.start()]
    end_marker = re.match(r"\s+(?P<cue>eod|end of day|ends)\b", after, re.I)
    if end_marker and (phrase.casefold() == "today" or end_marker["cue"].casefold() != "ends"):
        expression += end_marker[0]
        after = after[end_marker.end():]
    # An excerpt such as "18 December" must not drop the source's exclusive qualifier.
    qualifier = re.search(r"\b(on or before|no later than|before)\s+$", before, re.I)
    if qualifier:
        expression = qualifier[0] + expression
        before = before[:qualifier.start()]
    if _DATE_CONFLICT.search(_URL.sub("", before).rstrip()) or _DATE_CONFLICT.search(_URL.sub("", after).strip()):
        return _Deadline(unclear=True)
    if re.match(r"\s+(?:UTC|GMT|[A-Za-z_]+/[A-Za-z_]+|\d{4}\b|or\b)", after, re.I):
        return _Deadline(unclear=True)
    options = resolve_deadline_alternatives(expression, anchor)
    if options:
        return _Deadline(options[0], established=True, alternatives=options if len(options) > 1 else ())
    _, bounds = resolve_deadline_range(expression, anchor)
    if bounds:
        return _Deadline(bounds[1], established=True, range_start=bounds[0])
    recognized, day = resolve_deadline(expression, anchor)
    if recognized:
        return _Deadline(day, established=day is not None, unclear=day is None)
    if _NO_DATE.fullmatch(expression):
        return _Deadline()
    if timed := _TIMED_DATE.search(expression):
        # A written calendar day is usable when the extract agrees with it.
        # No timezone conversion or urgency inference from timed forms here.
        _, literal_day = resolve_deadline(timed[1], None)
        if literal_day and literal_day == task.due_date:
            return _Deadline(literal_day)
    return _Deadline(unclear=True)


def _priority_cues(clause: str, following: str) -> tuple[list[str], str | None]:
    if not clause or _CANCELLED.search(clause):
        return [], None
    source = clause
    if _STANDALONE_CUE.match(following) and not _CANCELLED.search(following):
        source += " " + following
    low = _LOW.search(source)
    high = [
        cue[0] for cue in _HIGH.finditer(source)
        if not re.search(r"\b(?:not|no|never)\s+(?:particularly\s+|very\s+)?$", source[:cue.start()], re.I)
    ]
    return high, low[0] if low else None


def _priority_for_task(
    high: list[str], low: str | None, day: date | None, local: date | None, deadline: str | None,
) -> tuple[Priority, str | None, bool]:
    if day and local and deadline and (day - local).days <= 1:
        return "high", deadline, False
    if high and low:
        return "normal", None, True
    if high:
        return "high", high[0], False
    if low:
        return "low", low, False
    return "normal", None, False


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


def _owner_conflict(
    owner: str | None, owner_quote: str | None, identity: tuple[str, ...], recipients: tuple[str, ...],
) -> bool:
    """Flag incompatible explicit mailbox identities without inferring an assignee."""
    if owner is None or owner_quote is None:
        return False
    aliases: dict[str, set[str]] = {}
    for value in (*identity, *recipients):
        if "@" not in value:
            continue
        address = _owner_key(value)
        aliases.setdefault(address, set()).add(address)
        aliases.setdefault(address.split("@", 1)[0], set()).add(address)
    if len(identity) == 2:
        aliases.setdefault(_owner_key(identity[0]), set()).add(_owner_key(identity[1]))
    declared = aliases.get(_owner_key(owner), set())
    grounded = aliases.get(_owner_key(owner_quote), set())
    return len(declared) == len(grounded) == 1 and declared != grounded


def validate_extraction(
    result: TaskExtractionResult, email_context: str, *, recipient_names: dict[str, str] | None = None,
    mailbox_identity: tuple[str, str | None] | None = None,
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
    current_day = local_received_date(email)
    messages = _messages(subject, body, current_day, received_in_ist(email))
    tasks = []
    for task in result.tasks:
        evidence = task.evidence
        message, clause, following, grounded_action, position = _task_source(task, messages)
        unsupported = any(
            quote is not None and not any(quote in text for text in source)
            for quote in (grounded_action, evidence.deadline)
        )
        if recipient_names is None and evidence.owner is not None:
            unsupported |= (
                evidence.owner not in metadata and not any(evidence.owner in text for text in source)
            )
        other_quotes = [
            other.evidence.task for other in result.tasks
            if other is not task and (message is None or other.evidence.task != task.evidence.task)
        ]
        owner_clause = scope_owner_clause(clause, grounded_action, other_quotes)
        list_intro, list_line = list_request(message.text, position) if message else (None, "")
        if list_intro is not None:
            owner_clause = without_list_marker(owner_clause)
        if any(quote in clause for quote in other_quotes):
            own = grounded_action
            clause = "" if any(quote in own or own in quote for quote in other_quotes) else own
            following = ""
        elif any(quote in following for quote in other_quotes):
            following = ""
        deadline = _date_for_task(
            task, message, clause, following, messages, len(result.tasks) == 1,
        )
        high_cues, low_cue = _priority_cues(clause, following)
        priority, cue, priority_review = _priority_for_task(
            high_cues, low_cue, deadline.day if deadline.established else None,
            current_day, evidence.deadline or deadline.evidence,
        )
        # Preserve an exact, task-local priority quote when it still supports the value.
        if (priority == task.priority and cue and evidence.priority and cue in evidence.priority
                and (evidence.priority in clause or evidence.priority in following)):
            cue = evidence.priority
        owner_quote = evidence.owner
        owner = _normalize_owner(task.owner, owner_quote, identity, recipients)
        owner_review = _owner_conflict(owner, owner_quote, identity, recipients) or owner is None
        model_review = task.requires_review
        ownership = Ownership()
        list_scope = f"{list_intro or ''}\n{list_line}"
        conditional = bool(_CONDITIONAL.search(clause) or _CONDITIONAL.search(list_scope)
                           or _LIST_CONDITION.search(list_scope))
        if recipient_names is not None:
            if (message is not None and owner_clause and not _CANCELLED.search(owner_clause)
                    and not _CANCELLED.search(list_scope)
                    and (message.current or any(
                        part.current and _RENEWS_ORIGINAL.search(part.text) for part in messages[1:]
                    ))):
                ownership = resolve_owner(
                    email, recipient_names, clause=owner_clause, message=message.text, current=message.current,
                    author=message.author, proposed_owner=task.owner, proposed_evidence=owner_quote,
                    grounded_deadline_options=evidence.deadline if deadline.alternatives else None,
                    mailbox_identity=mailbox_identity,
                    list_intro=list_intro,
                    request_scope=list_scope if list_intro is not None else None,
                )
            owner, owner_quote = ownership.name, ownership.evidence
            owner_review = owner is None
            if (task.owner is None and ownership.straightforward and len(result.tasks) == 1
                    and (evidence.owner is None or evidence.owner == ownership.evidence)
                    and all(part.current for part in messages)
                    and "has_attachments" not in (email.get("classification_flags") or [])
                    and ownership_explains_review(
                        owner_clause, subject, body, deadline_grounded=deadline.established
                    )):
                model_review = False
        joint_owners = shared_owners(owner_clause)
        review_reasons = []
        if owner_review and not joint_owners:
            review_reasons.append("The email does not clearly establish who owns this task.")
        if message is None:
            review_reasons.append("The supporting action could not be located unambiguously.")
        if conditional:
            review_reasons.append("The action depends on a condition in the email.")
        if _CANCELLED.search(clause) or _CANCELLED.search(list_scope):
            review_reasons.append("The email raises doubt about whether this action is still open.")
        tasks.append(task.model_copy(update={
            "owner": owner,
            "due_date": deadline.day,
            "priority": priority,
            "evidence": evidence.model_copy(update={"task": grounded_action, "owner": owner_quote, "priority": cue,
                                                    "deadline": deadline.evidence or evidence.deadline}),
            "requires_review": (
                model_review or unsupported or deadline.unclear or priority_review
                or (task.priority != "normal" and cue is None)
                or owner_review or conditional or bool(_CANCELLED.search(clause) or _CANCELLED.search(list_scope))
            ),
        }).with_assessment(TaskAssessment(
            deadline_alternatives=deadline.alternatives,
            deadline_range_start=deadline.range_start,
            due_time=deadline.due_time,
            deadline_unclear=deadline.unclear,
            explicit_urgency=any(value.casefold() != "eod" for value in high_cues),
            explicit_non_urgency=low_cue is not None,
            review_reasons=tuple(review_reasons),
            action_grounded=any(grounded_action in text for text in source),
            action_location_ambiguous=message is None,
            shared_owners=joint_owners,
            owner_address=ownership.address,
            explicit_assignment=ownership.explicit_assignment and message is not None and message.current,
        )))
    return TaskExtractionResult(tasks=tasks)
