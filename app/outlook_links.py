"""Validate original Outlook message links before displaying or exporting them."""

import re
from urllib.parse import parse_qsl, unquote, urlsplit

from app.real_email_gate import contains_application_secret


_OUTLOOK_HOSTS = {
    "outlook.live.com", "outlook.office.com", "outlook.office365.com", "outlook.cloud.microsoft",
}
_ITEM = re.compile(r"[A-Za-z0-9_+=/-]+")
_DEEP_LINK = re.compile(r"/mail(?:/\d+)?/(?:id|deeplink/read)/([^/]+)/?")


def safe_outlook_link(value: str | None) -> str | None:
    if (
        not value or len(value) > 4096 or "\\" in value
        or any(character.isspace() or ord(character) < 32 for character in value)
        or contains_application_secret(value)
    ):
        return None
    try:
        link = urlsplit(value)
        if (
            link.scheme != "https" or link.hostname not in _OUTLOOK_HOSTS or link.port not in (None, 443)
            or link.username is not None or link.password is not None or link.fragment
        ):
            return None
        pairs = parse_qsl(link.query, keep_blank_values=True, strict_parsing=True, max_num_fields=5)
        options = {key.casefold(): field for key, field in pairs}
        if len(pairs) != len(options) or options.get("ispopout", "1") not in ("0", "1"):
            return None
        if link.path.casefold().rstrip("/") == "/owa":
            if (
                set(options) <= {"itemid", "exvsurl", "viewmodel", "ispopout"}
                and options.get("exvsurl", "1") in ("0", "1")
                and options.get("viewmodel", "ReadMessageItem") == "ReadMessageItem"
                and _ITEM.fullmatch(options.get("itemid", ""))
            ):
                return value
        elif match := _DEEP_LINK.fullmatch(link.path):
            if set(options) <= {"ispopout"} and _ITEM.fullmatch(unquote(match[1])):
                return value
    except ValueError:
        return None
    return None
