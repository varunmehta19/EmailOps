"""Render confirmed EmailOps deadlines as Free Outlook appointments."""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from hashlib import sha256
from html import escape
from html.parser import HTMLParser
import json

from app.email_filter import is_calendar_message
from app.models import EmailStatus, Task, TaskStatus, User
from app.outlook_links import safe_outlook_link
from app.real_email_gate import contains_application_secret
from app.task_timing import IST, TaskTiming, classify_task


GRAPH_TIMEZONE = "India Standard Time"
REMINDER_MINUTES = 15 * 60
TIMED_DURATION = timedelta(minutes=1)


def _safe_line(value: str | None, limit: int) -> str | None:
    if value and not contains_application_secret(value):
        return " ".join(value.split())[:limit] or None
    return None


def _confirmed_owner(task: Task, user: User) -> bool:
    if not task.owner or task.needs_review:
        return False
    # Personal-task persistence already rejects third-party assignments. Guard
    # legacy rows with an explicit foreign address, honoring confirmed joint work.
    owner = task.owner.strip().casefold()
    address = user.ms_email.strip().casefold()
    if "@" not in owner or owner == address:
        return True
    original = task.llm_raw if isinstance(task.llm_raw, dict) else {}
    accepted = {address, (user.display_name or "").strip().casefold()} - {""}
    return any(isinstance(name, str) and name.strip().casefold() in accepted
               for name in original.get("shared_owners") or [])


@dataclass(frozen=True, slots=True)
class CalendarAppointment:
    day: date
    subject: str
    text: str
    source_link: str | None = None
    due_time: time | None = None

    @property
    def fingerprint(self) -> str:
        fields = [self.day.isoformat(), self.subject, self.text]
        return sha256(json.dumps(fields, ensure_ascii=False).encode()).hexdigest()

    def reminder_is_future(self, instant: datetime) -> bool:
        previous_morning = datetime.combine(self.day - timedelta(days=1), time(9), IST)
        return instant < previous_morning

    def payload(self, instant: datetime) -> dict:
        first = datetime.combine(self.day, self.due_time or time.min)
        last = first + (timedelta(days=1) if self.due_time is None else TIMED_DURATION)
        offset = REMINDER_MINUTES + (self.due_time.hour * 60 + self.due_time.minute if self.due_time is not None else 0)
        lines = [escape(line) for line in self.text.splitlines()]
        if self.source_link:
            link = escape(self.source_link, quote=True)
            lines[-1] = f'Original Outlook email: <a href="{link}">{link}</a>'
        body = "".join(f"<div>{line}</div>" for line in lines)
        return {
            "subject": self.subject,
            "body": {"contentType": "html", "content": body},
            "start": {"dateTime": first.isoformat(), "timeZone": GRAPH_TIMEZONE},
            "end": {"dateTime": last.isoformat(), "timeZone": GRAPH_TIMEZONE},
            "isAllDay": self.due_time is None,
            "showAs": "free",
            "isReminderOn": self.reminder_is_future(instant),
            "reminderMinutesBeforeStart": offset,
        }


def appointment_for(
    task: Task, user: User, today: date, *, timing: TaskTiming | None = None,
) -> CalendarAppointment | None:
    email = task.email
    if (task.status != TaskStatus.PENDING or task.deadline_unclear or not _confirmed_owner(task, user)
            or email is None or email.skip_reason or email.status == EmailStatus.SKIPPED
            or is_calendar_message(email.graph_message_type)
            or "calendar_message" in (email.classification_flags or [])):
        return None
    timing = timing or classify_task(task, today)
    if len(timing.dates) != 1 or not date.min < timing.dates[0] < date.max:
        return None
    day = timing.dates[0]
    subject = task.title
    if not subject or not subject.strip() or contains_application_secret(subject):
        return None
    owner = _safe_line(user.display_name, 255) or _safe_line(user.ms_email, 320)
    source_link = safe_outlook_link(email.web_link)
    clock_text = f" {timing.due_time.isoformat()} IST" if timing.due_time is not None else ""
    fields = (
        ("Description", _safe_line(task.notes, 600)),
        ("Priority", timing.priority.value.title()),
        ("Deadline", day.isoformat() + clock_text),
        ("Owner", owner),
        ("Status", "Pending"),
        ("Source subject", _safe_line(email.subject, 255)),
        ("Source sender", _safe_line(email.sender_name, 255) or _safe_line(email.sender_email, 320)),
        ("Original Outlook email", source_link),
    )
    content = "\n".join(f"{name}: {value}" for name, value in fields if value)
    return CalendarAppointment(day, subject, content, source_link, timing.due_time)


def _utc_stamp(value: dict) -> datetime | None:
    try:
        stamp = datetime.fromisoformat(value["dateTime"])
        zone = {"UTC": timezone.utc, GRAPH_TIMEZONE: IST, IST.key: IST}.get(value["timeZone"])
    except (KeyError, ValueError, TypeError):
        return None
    if zone is None:
        return None
    return (stamp if stamp.tzinfo is not None else stamp.replace(tzinfo=zone)).astimezone(timezone.utc)


class _BodyReader(HTMLParser):
    """Ignore Outlook's HTML wrappers and retain the explicit source hyperlink."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.links = set()
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"head", "style", "script"}:
            self.hidden += 1
        if not self.hidden:
            if tag in {"br", "div", "p", "li", "tr"}:
                self.parts.append(" ")
            if tag == "a":
                self.links.add(dict(attrs).get("href"))

    def handle_endtag(self, tag):
        if tag in {"head", "style", "script"} and self.hidden:
            self.hidden -= 1
        if tag in {"div", "p", "li", "tr"} and not self.hidden:
            self.parts.append(" ")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def _body_matches(value: object, appointment: CalendarAppointment) -> bool:
    if not isinstance(value, dict) or not isinstance(content := value.get("content"), str):
        return False
    content_type = str(value.get("contentType", "")).casefold()
    if content_type == "html":
        reader = _BodyReader()
        reader.feed(content)
        reader.close()
        if appointment.source_link and appointment.source_link not in reader.links:
            return False
        content = "".join(reader.parts)
    elif content_type != "text" or appointment.source_link:
        return False
    return " ".join(content.split()) == " ".join(appointment.text.split())


def appointment_changes(event: dict, appointment: CalendarAppointment, instant: datetime) -> dict:
    wanted = appointment.payload(instant)
    changes = {key: wanted[key] for key in ("subject", "showAs") if event.get(key) != wanted[key]}
    if not _body_matches(event.get("body"), appointment):
        changes["body"] = wanted["body"]
    moved = event.get("isAllDay") is not wanted["isAllDay"] or any(
        _utc_stamp(event.get(boundary) or {}) != _utc_stamp(wanted[boundary]) for boundary in ("start", "end")
    )
    if moved:
        changes.update({key: wanted[key] for key in ("start", "end", "isAllDay")})
    if appointment.reminder_is_future(instant):
        if any(event.get(key) != wanted[key] for key in ("isReminderOn", "reminderMinutesBeforeStart")):
            changes.update({key: wanted[key] for key in ("isReminderOn", "reminderMinutesBeforeStart")})
    elif moved or (event.get("isReminderOn") is True
                   and event.get("reminderMinutesBeforeStart") != wanted["reminderMinutesBeforeStart"]):
        changes["isReminderOn"] = False
        changes["reminderMinutesBeforeStart"] = wanted["reminderMinutesBeforeStart"]
    return changes
