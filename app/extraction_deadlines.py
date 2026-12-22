"""Resolve grounded date-only deadlines using the message that states them."""

import re
from datetime import date, datetime, time, timedelta, timezone
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from app.task_timing import IST


_MONTHS = {
    alias: index
    for index, name in enumerate(
        "january february march april may june july august september october november december".split(), 1
    )
    for alias in (name, name[:3])
}
_MONTHS["sept"] = _MONTHS["sep"]
_ABBREVIATIONS = "|".join(name for name in sorted(_MONTHS, key=len, reverse=True) if len(name) <= 3 or name == "sept")
_MONTH = "(?:" + "|".join(name for name in _MONTHS if len(name) > 3 and name != "sept") + rf"|(?:{_ABBREVIATIONS})\.?)"
_MONTH_PERIOD = re.compile(rf"\b(?:{_ABBREVIATIONS})\.$", re.I)
_DATE_CONTINUATION = re.compile(r"[ \t]+(?:(?:at|by)[ \t]+)?\d", re.I)
_MONTH_DAY = r"\d{1,2}(?:st|nd|rd|th)?"
_DATE_SEPARATOR = r"(?:\s*,\s*|\s+)"
# A two-digit year must be a complete token and cannot be the hour of a clock.
_WRITTEN_YEAR = r"(?:\d{4}|\d{2})(?![\w:])"
_DAY_MONTH = rf"({_MONTH_DAY})\s+({_MONTH})(?:{_DATE_SEPARATOR}({_WRITTEN_YEAR}))?"
_MONTH_DAY_YEAR = rf"({_MONTH})\s+({_MONTH_DAY})(?:{_DATE_SEPARATOR}({_WRITTEN_YEAR}))?"
_DAY_FIRST = re.compile(_DAY_MONTH, re.I)
_MONTH_FIRST = re.compile(_MONTH_DAY_YEAR, re.I)
_YEAR_SUFFIX = re.compile(rf"{_DATE_SEPARATOR}{_WRITTEN_YEAR}")
_WEEKDAYS = {name: index for index, name in enumerate("monday tuesday wednesday thursday friday saturday sunday".split())}
_NUMBERS = dict(zip("zero one two three four five six seven eight nine ten".split(), range(11)))
_OFFSET = re.compile(r"in (\d{1,3}|[a-z]+) days?", re.I)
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
_NAMED_DAY = rf"(?:{_DAY_MONTH}|{_MONTH_DAY_YEAR})"
_ABSOLUTE_DAY = rf"(?:\d{{4}}-\d{{2}}-\d{{2}}|{_NAMED_DAY})"
_WEEKDAY = "(?:" + "|".join(_WEEKDAYS) + ")"
_DAY = rf"(?:today|tomorrow|{_WEEKDAY}(?:,\s+{_ABSOLUTE_DAY})?|{_ABSOLUTE_DAY})"
_EMPHASIS = r"(?:without fail|positively)"
_SEPARATOR = _DATE_SEPARATOR
_CLOSE = r"(?:eod|cob|eob|end of (?:the )?(?:day|business)|close of (?:the )?business|tonight)"
_CLOCK = r"(?:\d{1,2}(?::\d{2}(?::\d{2})?)?\s*[ap]\.?m\.?|\d{1,2}:\d{2}(?::\d{2})?)"
# Keep a timezone abbreviation uppercase, so trailing prose is not read as a zone.
_CLOCK_ZONE = rf"{_CLOCK}(?:\s+(?P<zone>(?:UTC|GMT)(?:\s*[+-]\d{{1,2}}(?::?\d{{2}})?)?|(?:IST|BST|CST|CDT|PST|PDT|EST|EDT|MST|MDT|CET|CEST|EET|EEST|AST|JST|KST|AEST|AEDT)\b|[+-]\d{{2}}:?\d{{2}}|[A-Za-z_]+(?:/[A-Za-z_+-]+)+|(?-i:[A-Z]{{2,5}})\b))?"
_INTERVAL = re.compile(r"\b(?:within|in)\s+(\d{1,4}|[a-z]+)\s+(hours?|hrs?|minutes?|mins?)\b", re.I)
_DAY_FIRST_TIME = re.compile(
    rf"\b(?P<day>{_DAY}){_SEPARATOR}(?:(?:{_CLOSE}|{_EMPHASIS}|at|by){_SEPARATOR})*(?P<clock>{_CLOCK_ZONE})(?!\w)",
    re.I,
)
_TIME_FIRST_DAY = re.compile(rf"\b(?P<clock>{_CLOCK_ZONE}){_SEPARATOR}(?:on\s+)?(?P<day>{_DAY})\b", re.I)
_EMPHATIC_DAY = re.compile(rf"\b(?:{_EMPHASIS}\s+(?:(?:by|on)\s+)?(?P<after>{_DAY})|"
                           rf"(?P<before>{_DAY}){_SEPARATOR}{_EMPHASIS})\b", re.I)
_CLOSING = re.compile(rf"\b(?:{_CLOSE}(?:\s+(?:on\s+)?(?P<after>{_DAY}))?|(?P<before>{_DAY})(?:['’]s)?\s+(?:(?:at|by)\s+)?{_CLOSE})\b", re.I)
_CLOSE_TIME = re.compile(rf"\b(?P<day>{_CLOSE})\s+(?:(?:at|by)\s+)?(?P<clock>{_CLOCK_ZONE})(?!\w)", re.I)
_STRONG = re.compile(r"\b(?:asap|as soon as possible|urgently|immediately|without delay)\b", re.I)
_FLEXIBLE = re.compile(
    r"(?:no deadline|no due date|at (?:your earliest|your) convenience|whenever (?:possible|you have time)|"
    r"when you (?:get a chance|get time|have time)|soon|when convenient)", re.I,
)
_QUALIFIED_DAY = re.compile(rf"\b(?:(?:by|on|before|no later than|on or before)\s+{_DAY}|in \w+ days?)\b", re.I)
_AMBIGUOUS_CLOCK = re.compile(rf"\b(?:{_DAY}\s+(?:at|by)\s+\d{{1,2}}\b|(?:at|by)\s+{_CLOCK})", re.I)
_BARE_RELATIVE = re.compile(r"\b(today|tomorrow)\b(?!['’])(?:\s*[,!?.]?\s*$|\s+(?=asap\b))", re.I)
_BARE_NAMED = re.compile(rf"\bby\s+(?P<date>{_NAMED_DAY})\b\s*[,!?.]?\s*$", re.I)


def received_in_ist(email: dict) -> datetime | None:
    if local_received_date(email) is None:
        return None
    return datetime.fromisoformat(email["received_at_utc"]).astimezone(IST)


def continues_written_date(text: str, boundary: int) -> bool:
    """Keep a dotted month abbreviation with its adjacent date or clock."""
    return bool(_DATE_CONTINUATION.match(text, boundary)
                and _MONTH_PERIOD.search(text, max(0, boundary - 6), boundary))


def written_year_suffix(citation: str, following: str) -> str:
    """Recover a written year adjacent to a grounded month/day citation."""
    match = _DAY_FIRST.fullmatch(citation) or _MONTH_FIRST.fullmatch(citation)
    if match and match[3] is None and (year := _YEAR_SUFFIX.match(following)):
        return year[0]
    return ""


def quoted_timestamp(header: str) -> datetime | None:
    if match := _SENT.fullmatch(header):
        for pattern in ("%d %B %Y %H:%M", "%B %d, %Y %H:%M"):
            try:
                wall = datetime.strptime(f"{match[1]} {match[2]}", pattern)
                return _explicit_stamp(wall.date(), f"{match[2]} {match[3]}", match[3])
            except _ZONE_FAILURES:
                continue
    if match := re.match(r"Sent:\s*(.+)", header, re.I):
        for parse in (datetime.fromisoformat, parsedate_to_datetime):
            try:
                stamp = parse(match[1])
                if stamp.utcoffset() is not None:
                    return stamp.astimezone(IST)
            except _ZONE_FAILURES:
                continue
    return None


def _time_zone(label: str | None):
    if label is None or label.upper() == "IST":
        return IST
    if label.upper() in ("GMT", "UTC"):
        return timezone.utc
    offset = re.fullmatch(r"(?:UTC|GMT)?\s*([+-])(\d{1,2})(?::?(\d{2}))?", label, re.I)
    if offset:
        sign, hour, minute = offset.groups()
        if int(minute or 0) >= 60:
            raise ValueError("Invalid timezone offset.")
        return timezone((1 if sign == "+" else -1) * timedelta(hours=int(hour), minutes=int(minute or 0)))
    return ZoneInfo(label)


def _explicit_stamp(day: date, clock: str, zone_label: str | None) -> datetime:
    if zone_label:
        clock = clock[:clock.rfind(zone_label)].strip()
    value = clock.lower().replace(".", "").replace(" ", "")
    meridiem = value[-2:] if value.endswith(("am", "pm")) else None
    numbers = (value[:-2] if meridiem else value).split(":")
    hour, minute, second = (*map(int, numbers), 0, 0)[:3]
    if meridiem:
        if not 1 <= hour <= 12:
            raise ValueError("Invalid twelve-hour deadline.")
        hour = hour % 12 + (12 if meridiem == "pm" else 0)
    parsed = time(hour, minute, second)
    zone = _time_zone(zone_label)
    stamp = datetime.combine(day, parsed, zone)
    if stamp.replace(fold=1).utcoffset() != stamp.utcoffset():
        raise ValueError("Ambiguous or nonexistent local time.")
    return stamp.astimezone(IST)


def special_deadline(
    clause: str, evidence: str | None, anchor: date | None, received: datetime | None,
) -> tuple[date | None, time | None, str] | None:
    """Resolve grounded clocks and new date shorthand without extrapolating vague wording."""
    explicit = [*(_DAY_FIRST_TIME.finditer(clause)), *(_TIME_FIRST_DAY.finditer(clause))]
    if not explicit:
        explicit = list(_CLOSE_TIME.finditer(clause))
    intervals = list(_INTERVAL.finditer(clause))
    closings = list(_CLOSING.finditer(clause))
    emphatic = list(_EMPHATIC_DAY.finditer(clause))
    named_date = _BARE_NAMED.search(clause) if not evidence else None
    urgent = next((m for m in _STRONG.finditer(clause)
                   if not re.search(r"\b(?:not|never|no)\s+(?:needed\s+|required\s+)?$", clause[:m.start()], re.I)), None)
    ambiguous_clock = _AMBIGUOUS_CLOCK.search(clause)
    if not (explicit or intervals or closings or emphatic or urgent or ambiguous_clock or named_date
            or (evidence and _FLEXIBLE.fullmatch(evidence.strip(" .!")))):
        return None
    if re.search(r"\b(?:not|no|never)\s+(?:needed\s+|required\s+)?(?:by\s+)?(?:eod|cob|eob|tonight)\b", clause, re.I):
        return None
    if re.search(r"\b(?:(?<!on )or|unless|instead of)\b", clause, re.I) and (
        explicit or intervals or closings or emphatic or named_date
    ):
        return None if evidence else (None, None, "")
    if explicit or intervals:
        if len(explicit) + len(intervals) != 1:
            return None, None, evidence or ""
        match = (explicit or intervals)[0]
        quote = match[0].rstrip(" .!?").casefold()
        cited = (evidence or "").rstrip(" .!?").casefold()
        if cited and not (cited in quote or quote in cited or _STRONG.fullmatch(cited) or _FLEXIBLE.fullmatch(cited)):
            return None, None, match[0]
        if re.search(r"\b(?:not|before|after)\s+$", clause[:match.start()], re.I):
            return None, None, match[0]
        if not evidence and re.search(
            r"\b(?:meeting|webinar|session|appointment|call)(?:\s+(?:is|starts|begins|scheduled))?$",
            clause[:match.start()].rstrip(), re.I,
        ):
            return None
        try:
            if explicit:
                zone = _time_zone(match["zone"])
                original_day = received.astimezone(zone).date() if received is not None else anchor
                day = (original_day if re.fullmatch(_CLOSE, match["day"], re.I)
                       else resolve_deadline(match["day"], original_day)[1])
                if day is None:
                    return None, None, match[0]
                stamp = _explicit_stamp(day, match["clock"], match["zone"])
            else:
                amount = int(match[1]) if match[1].isdecimal() else _NUMBERS.get(match[1].casefold())
                if received is None or not amount:
                    return None, None, match[0]
                minutes = amount * (60 if match[2].casefold().startswith("h") else 1)
                stamp = received + timedelta(minutes=minutes)
        except _ZONE_FAILURES:
            return None, None, match[0]
        return stamp.date(), stamp.time().replace(microsecond=0), match[0]
    if ambiguous_clock:
        return None, None, ambiguous_clock[0]
    if closings:
        match = closings[0]
        if len(closings) != 1:
            return None, None, match[0]
        # An adjacent unrecognized hour or timezone must not degrade to a date-only event.
        if re.match(r"\s+(?:at\s+|\d|[A-Z]{2,5}\b)", clause[match.end():]):
            return None, None, match[0]
        value = match["before"] or match["after"]
        day = resolve_deadline(value, anchor)[1] if value else anchor
        return day, None, match[0]
    if emphatic:
        match = emphatic[0]
        if len(emphatic) != 1 or re.search(r"\b(?:not|before|after)\s+$", clause[:match.start()], re.I):
            return None, None, match[0]
        if re.match(r"\s+(?:at\b|by\s+\d)", clause[match.end():], re.I):
            return None, None, match[0]
        return resolve_deadline(match["before"] or match["after"], anchor)[1], None, match[0]
    if evidence and not (_STRONG.fullmatch(evidence.strip(" .!")) or _FLEXIBLE.fullmatch(evidence.strip(" .!"))):
        return None
    if named_date:
        if re.search(r"\b(?:not|never|no)\s+$", clause[:named_date.start()], re.I):
            return None, None, named_date["date"]
        return resolve_deadline(named_date["date"], anchor)[1], None, named_date["date"]
    if qualified := _QUALIFIED_DAY.search(clause) or _BARE_RELATIVE.search(clause):
        day = resolve_deadline(qualified[0], anchor)[1]
        return day, None, qualified[0]
    if urgent and not re.search(r"\b(?:no rush|not urgent|no deadline|no due date)\b", clause, re.I):
        return anchor, None, urgent[0]
    return (None, None, "") if evidence else None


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
            month_number = _MONTHS.get(month.rstrip("."))
        if not month_number:
            return False, None
        if not year and anchor is None:
            return True, None
        try:
            if number[-1].isalpha():
                number, ordinal = number[:-2], number[-2:]
                value = int(number)
                suffix = {1: "st", 2: "nd", 3: "rd"}.get(value % 10, "th") if not 11 <= value % 100 <= 13 else "th"
                if ordinal != suffix:
                    return True, None
            # Use Python's standard two-digit year interpretation (00–68, 69–99).
            full_year = (datetime.strptime(year, "%y").year if len(year) == 2 else int(year)) if year else anchor.year
            day = date(full_year, month_number, int(number))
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
    if text.startswith("by between "):
        return True, None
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
    text = re.sub(r"\s+(?:eod|end of day)$", "", text)
    is_range, bounds = resolve_deadline_range(text, anchor)
    if is_range:
        return True, bounds[1] if bounds else None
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


def _inherit_month(option: str, final_option: str) -> str:
    match = _DAY_FIRST.fullmatch(final_option)
    if re.fullmatch(_MONTH_DAY, option) and match:
        return option + final_option[len(match[1]):]
    return option


def resolve_deadline_range(phrase: str, anchor: date | None) -> tuple[bool, tuple[date, date] | None]:
    text = " ".join(phrase.casefold().strip(" \t.!?").split())
    match = re.fullmatch(
        r"(?:(?:from )?(.+?) (?:to|through) (.+)|between (.+?) and (.+)|(.+?)\s*[–—]\s*(.+))", text,
    )
    if not match:
        return False, None
    first, last = next((a, b) for a, b in zip(match.groups()[::2], match.groups()[1::2]) if a)
    first_recognized, start = _calendar_date(_inherit_month(first, last), anchor)
    last_recognized, end = _calendar_date(last, anchor)
    return first_recognized and last_recognized, (start, end) if start and end and start <= end else None


def resolve_deadline_alternatives(phrase: str, anchor: date | None) -> tuple[date, ...]:
    """Resolve complete date options for one deadline when every option is clear."""
    expression = " ".join(phrase.casefold().strip(" \t.!?").split())
    expression = re.sub(r"^(?:the )?deadline(?: for [\w -]+)? is ", "", expression)
    qualifier = re.match(r"(?:on or before|no later than|before|by|on) ", expression)
    prefix = qualifier[0] if qualifier else ""
    options = expression[len(prefix):].removeprefix("either ").split(" or ")
    if len(options) < 2:
        return ()

    candidates = set()
    for option in options:
        if re.match(r"(?:on|by|before|after|until|not|no later than)\b", option):
            return ()
        _, day = resolve_deadline(prefix + _inherit_month(option, options[-1]), anchor)
        if day is None:
            return ()
        candidates.add(day)
    return tuple(sorted(candidates))
