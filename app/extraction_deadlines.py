"""Resolve grounded date-only deadlines using the message that states them."""

import re
from datetime import date, datetime, timedelta
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


_MONTHS = {
    alias: index
    for index, name in enumerate(
        "january february march april may june july august september october november december".split(), 1
    )
    for alias in (name, name[:3])
}
_WEEKDAYS = {name: index for index, name in enumerate("monday tuesday wednesday thursday friday saturday sunday".split())}
_NUMBERS = dict(zip("zero one two three four five six seven eight nine ten".split(), range(11)))
_OFFSET = re.compile(r"in (\d{1,3}|[a-z]+) days?", re.I)
_DAY_FIRST = re.compile(r"(\d{1,2}) ([a-z]+)(?: (\d{4}))?", re.I)
_MONTH_FIRST = re.compile(r"([a-z]+) (\d{1,2})(?:,? (\d{4}))?", re.I)
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_NUMERIC_DATE = re.compile(r"\d{1,2}[/.\-]\d{1,2}(?:[/.\-]\d{2,4})?")
_SENT = re.compile(r"Sent:\s*(.+?) at (\d{2}:\d{2}) ([\w+\-/]+)", re.I)
_SPANISH_MONTHS = {
    name: index for index, name in enumerate(
        "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split(), 1
    )
}
_SPANISH_DATE = re.compile(r"(antes del |el )?(\d{1,2}) de ([a-z]+)(?: de (\d{4}))?")
_ZONE_FAILURES = (ValueError, TypeError, OverflowError, ZoneInfoNotFoundError)


def local_received_date(email: dict) -> date | None:
    try:
        utc = datetime.fromisoformat(email["received_at_utc"])
        local = datetime.fromisoformat(email["received_at_local"])
        zone = ZoneInfo(email["timezone"])
        if utc.utcoffset() == timedelta(0) and local.isoformat() == utc.astimezone(zone).isoformat():
            return local.date()
    except (KeyError, *_ZONE_FAILURES):
        pass
    return None


def quoted_date(header: str) -> date | None:
    match = _SENT.fullmatch(header)
    if match:
        for pattern in ("%d %B %Y %H:%M", "%B %d, %Y %H:%M"):
            try:
                ZoneInfo(match[3])
                return datetime.strptime(f"{match[1]} {match[2]}", pattern).date()
            except _ZONE_FAILURES:
                continue
    if (value := re.match(r"Sent:\s*(.+)", header, re.I)) is not None:
        for parse in (datetime.fromisoformat, parsedate_to_datetime):
            try:
                stamp = parse(value[1])
                if stamp.utcoffset() is not None:
                    return stamp.date()
            except _ZONE_FAILURES:
                continue
    return None


def _calendar_date(text: str, anchor: date | None) -> tuple[bool, date | None]:
    weekday, comma, value = text.partition(",")
    has_weekday = bool(comma and weekday in _WEEKDAYS)
    if has_weekday:
        text = value.strip()
    if _ISO_DATE.fullmatch(text):
        try:
            day = date.fromisoformat(text)
        except ValueError:
            return True, None
    else:
        spanish = _SPANISH_DATE.fullmatch(text)
        if spanish:
            _, number, month, year = spanish.groups()
            month_number = _SPANISH_MONTHS.get(month)
        else:
            match = _DAY_FIRST.fullmatch(text)
            if match:
                number, month, year = match.groups()
            else:
                match = _MONTH_FIRST.fullmatch(text)
                if not match:
                    return bool(_NUMERIC_DATE.fullmatch(text)), None
                month, number, year = match.groups()
            month_number = _MONTHS.get(month)
        if not month_number:
            return False, None
        if not year and anchor is None:
            return True, None
        try:
            day = date(int(year) if year else anchor.year, month_number, int(number))
        except ValueError:
            return True, None
        if not year and day < anchor:
            # A past date without a year could be overdue or refer to next year.
            return True, None
    if has_weekday and day.weekday() != _WEEKDAYS[weekday]:
        return True, None
    return True, day


def resolve_deadline(phrase: str, anchor: date | None) -> tuple[bool, date | None]:
    """Return whether the wording is covered and its day, if established."""
    text = " ".join(phrase.casefold().strip(" \t.!?").split())
    described = re.fullmatch(
        r"(?:the )?deadline(?: for [\w -]+)? is (.+)|"
        r"(?:the )?(.+?) deadline (?:stays in place|still applies)", text,
    )
    if described:
        text = described[1] or described[2]
    elif not re.match(r"^(?:no later than|on or before|by|on|to|before)\b", text):
        suffix = re.search(r"\b(by (?:monday|tuesday|wednesday|thursday|friday|saturday|sunday),? .+)$", text)
        if suffix:
            text = suffix[1]
    exclusive = text.startswith(("before ", "antes del "))
    text = re.sub(r"^(?:no later than|on or before|by|on|to|before) ", "", text)
    text = text.removesuffix(" deadline")
    offsets = {"today": 0, "today ends": 0, "eod": 0, "end of day": 0, "tomorrow": 1}
    offset = offsets.get(text)
    if text in _WEEKDAYS:
        offset = (_WEEKDAYS[text] - anchor.weekday()) % 7 if anchor else 0
    elif match := _OFFSET.fullmatch(text):
        amount = match[1]
        offset = int(amount) if amount.isdecimal() else _NUMBERS.get(amount)
    if offset is not None:
        try:
            if anchor is None or (exclusive and text != "today ends"):
                return True, None
            return True, anchor + timedelta(days=offset)
        except OverflowError:
            return True, None
    recognized, day = _calendar_date(text, anchor)
    if not recognized and re.search(r"\b(?:today|tomorrow|yesterday|eod|next|this)\b", text):
        return True, None
    if exclusive and day:
        try:
            day -= timedelta(days=1)
        except OverflowError:
            day = None
    return recognized, day
