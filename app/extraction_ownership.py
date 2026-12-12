"""Resolve a grounded task's owner from its own message and action."""

import re
from dataclasses import dataclass


_PERSON = r"(?:[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|[^\W\d_][\w’'-]*(?:[ \t]+[^\W\d_][\w’'-]*){0,3})"
_GREETING = re.compile(rf"^\s*(?:hi|hello|hey|dear)\s+(?P<person>{_PERSON})\s*[,!:]", re.I)
_ADDRESS = re.compile(rf"^\s*(?P<person>{_PERSON})\s*[:,]\s*", re.I)
_COMMITMENT = re.compile(r"^\s*(?P<cue>I\s+(?:will|shall|can commit to)|I['’]ll)\s+", re.I)
_ASSIGNMENT = re.compile(
    rf"^\s*(?P<person>{_PERSON})\s+(?i:will|shall|must|should|is assigned to|is responsible for|"
    r"has agreed to|needs to)\s+"
)
_OWNER_LABEL = re.compile(rf"(?:\b(?i:owner|assigned to)\s*:\s*|\b(?i:assigned to)\s+)(?P<person>{_PERSON})(?=[.!?;]|$)")
_NEXT_ACTOR = re.compile(
    rf"(?:,?\s+\b(?:and|but)\s+|,\s+)(?=(?:{_PERSON})\s+(?i:will|shall|must|needs to)\s+)"
)
_QUOTED_HEADER = re.compile(r"(?im)^(?:from|sent|to|cc|subject|date):[^\n]*\n?")
_REQUEST = re.compile(
    r"^\s*(?:(?:please|kindly)\s+|(?:could|can|would|will)\s+you\s+|"
    r"(?:send|prepare|submit|review|approve|update|create|share|confirm|provide|"
    r"complete|schedule|check|finish|upload|draft|contact|arrange|deliver|"
    r"post|export|file|pay|reply|forward|book|revise|sign|return|add|remove|"
    r"organize|verify|run|collect|print|renew|publish|cancel)\b)", re.I,
)
_NON_PERSON = re.compile(
    r"^(?:(?:i|we|you|they|he|she|it|someone|anyone|everyone|all|team|folks|both|nobody|"
    r"one of you|the team|please|kindly|thanks|regards|note|subject|to|from|sent|cc|fyi|"
    r"the .+|our .+|your .+|this .+|that .+|please .+|kindly .+|note .+|.+ team|.+ department))$"
    r"|\b(?:and|or)\b", re.I,
)
_UNCERTAIN_OWNER = re.compile(
    r"\b(?:someone|anyone|either|one of you|whoever|who can|who will|not sure who|"
    r"owner (?:TBD|undecided)|may (?:take|handle|own)|might|perhaps)\b"
    r"|\b(?:or|and)\s+(?-i:[A-Z][\w’'-]*)\s+(?:will|shall|must|can)\b", re.I,
)
_REVIEW_CUE = re.compile(
    r"\b(?:if|unless|subject to|pending|depending on|tentative|provisional|"
    r"if possible|when ready|once|as agreed|maybe|might|probably|"
    r"unclear|TBD|TBC|to be confirmed|not sure|not confirmed|awaiting|"
    r"hold off|on hold|for approval|attached|attachment|"
    r"as discussed|see below|whenever possible)\b", re.I,
)
_DEADLINE_HINT = re.compile(
    r"\b(?:by|before|after|due|until|next|within|tomorrow|today|EOD|COB|"
    r"Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\b|\b\d{1,4}[-/]\d{1,2}\b",
    re.I,
)
_SIGNOFF = re.compile(r"(?:thank(?:s| you)|regards|best)[.! ,]*", re.I)
_COURTESY = re.compile(
    r"(?:(?:I )?hope (?:this (?:email|message) finds you well|you(?: are|['’]re) (?:doing )?well)"
    r"|how are you(?: doing)?|good (?:morning|afternoon|evening))[.!?, ]*", re.I,
)


@dataclass(frozen=True, slots=True)
class Ownership:
    name: str | None = None
    evidence: str | None = None
    straightforward: bool = False


def _person(value: str) -> bool:
    return bool(value and len(value) <= 255 and not _NON_PERSON.search(value))


def scope_owner_clause(clause: str, quote: str, others: list[str]) -> str:
    if not any(other in clause for other in others):
        return clause
    units = [unit for unit in _NEXT_ACTOR.split(clause) if quote in unit]
    if len(units) == 1 and not any(other in units[0] for other in others):
        # Require distinct action excerpts on both sides of an actor boundary.
        return units[0]
    return ""


def _identity(value: str, evidence: str, email: dict, recipient_names: dict[str, str]) -> Ownership:
    """Use a verified display name only when the source names it unambiguously."""
    candidates = {
        name for address, name in recipient_names.items()
        if address.casefold() in {item.casefold() for item in email.get("to") or []}
        and _person(name)
        and value.casefold() in {address.casefold(), name.casefold(), name.split()[0].casefold()}
    }
    return Ownership(next(iter(candidates)) if len(candidates) == 1 else value, evidence, True)


def resolve_owner(
    email: dict, recipient_names: dict[str, str], *, clause: str, message: str,
    current: bool, author: tuple[str, str] | None,
    proposed_owner: str | None, proposed_evidence: str | None,
) -> Ownership:
    """Apply source-supported precedence within a single task clause."""
    text = clause.strip()
    if not text or _UNCERTAIN_OWNER.search(text):
        return Ownership()
    greeting = _GREETING.match(message if current else _QUOTED_HEADER.sub("", message))
    inline_greeting = _GREETING.match(text)
    if inline_greeting:
        text = text[inline_greeting.end():].strip()
    text = re.sub(r"^(?:please )?note(?: that)?\s+", "", text, flags=re.I)
    address = _ADDRESS.match(text)
    if address and _REQUEST.match(text[address.end():]):
        text = text[address.end():].strip()
    else:
        address = None
    commitment = _COMMITMENT.match(text)
    assignment = _ASSIGNMENT.match(text) if commitment is None else None
    label = _OWNER_LABEL.search(text)
    explicit = [match["person"] for match in (assignment, label) if match]
    if explicit:
        if len({name.casefold() for name in explicit}) != 1 or not _person(explicit[0]):
            return Ownership()
        # "We will" and pronoun subjects are ambiguous; keep explicit human names.
        return _identity(explicit[0], explicit[0], email, recipient_names)
    if commitment:
        if current:
            sender = email.get("sender") or {}
            owner = sender.get("name") or sender.get("email")
            if isinstance(owner, str) and _person(owner):
                return Ownership(owner, commitment["cue"], True)
        elif author:
            return Ownership(*author, straightforward=True)
        return Ownership()
    if re.match(r"^(?:we|they|you and|[Ii](?:\s+am|\s+can))\b", text):
        return Ownership()
    # Preserve a source-grounded named assignment when the grammar is outside
    # the small set of deterministic patterns above, e.g. a non-English clause.
    if (proposed_owner and proposed_evidence and proposed_evidence in text
            and proposed_owner.casefold() in proposed_evidence.casefold()
            and re.search(rf"(?<!\w){re.escape(proposed_owner)}(?!\w)", text, re.I)
            and not _REQUEST.match(text)
            and _person(proposed_owner)):
        return _identity(proposed_owner, proposed_evidence, email, recipient_names)
    if not _REQUEST.match(text):
        return Ownership()
    if contact := address or greeting:
        name = contact["person"]
        if inline_greeting and address and name.casefold() != inline_greeting["person"].casefold():
            return Ownership()
        if _person(name):
            return _identity(name, name, email, recipient_names)
        return Ownership()
    if current:
        to = email.get("to")
        if isinstance(to, list) and len(to) == 1 and isinstance(to[0], str) and "@" in to[0]:
            return _identity(to[0], to[0], email, recipient_names)
    return Ownership()


def ownership_explains_review(clause: str, subject: str, body: str, *, deadline_grounded: bool) -> bool:
    """Only infer an ownership-only review for a clear standalone request."""
    if _REVIEW_CUE.search(subject) or _REVIEW_CUE.search(body):
        return False
    if not deadline_grounded and _DEADLINE_HINT.search(clause):
        return False
    before, match, after = body.partition(clause)
    if not match:
        return False
    leading = before.strip()
    if greeting := _GREETING.match(leading):
        leading = leading[greeting.end():].strip()
    trailing = after.strip(".!?; \r\n\t")
    return (
        (not leading or _COURTESY.fullmatch(leading) is not None)
        and (not trailing or _SIGNOFF.fullmatch(trailing) is not None)
    )
