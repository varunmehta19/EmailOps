"""Allow Gemini to receive only explicitly approved synthetic fixtures."""

import json
import re
from hashlib import sha256
from pathlib import Path
from types import MappingProxyType
from typing import Mapping


_FIXTURE_DIRECTORY = Path(__file__).resolve().parents[1] / "data" / "synthetic_emails"
_CASE_ID = re.compile(r"[A-Za-z0-9_-]+")

# Add a case ID and its content digest only after the user approves the fixture.
_APPROVED_FIXTURES: Mapping[str, str] = MappingProxyType({
    "task100-qa-handoff": "110dc5ec3efafa5e68df8a8df206a194e67d72a357e8f30118f221315fb1fab9",
})


class SyntheticEmailGateError(ValueError):
    """A fixture failed approval or integrity checks before transmission."""


def load_approved_email_context(case_id: str) -> str:
    """Return the verified UTF-8 JSON text for one approved fixture."""
    if type(case_id) is not str or not _CASE_ID.fullmatch(case_id):
        raise SyntheticEmailGateError("An approved synthetic fixture ID is required.")
    approved_digest = _APPROVED_FIXTURES.get(case_id)
    if approved_digest is None:
        raise SyntheticEmailGateError("The synthetic fixture is not approved.")

    try:
        directory = _FIXTURE_DIRECTORY.resolve(strict=True)
        fixture = (directory / f"{case_id}.json").resolve(strict=True)
        if fixture.parent != directory or not fixture.is_file():
            raise SyntheticEmailGateError("The approved fixture location is invalid.")
        context = fixture.read_text(encoding="utf-8")
    except (OSError, RuntimeError, UnicodeError):
        raise SyntheticEmailGateError("The approved fixture could not be read.") from None

    if sha256(context.encode("utf-8")).hexdigest() != approved_digest:
        raise SyntheticEmailGateError("The fixture differs from the approved content.")

    try:
        payload = json.loads(context)
    except (ValueError, RecursionError):
        raise SyntheticEmailGateError("The approved fixture is not valid JSON.") from None
    if not isinstance(payload, dict):
        raise SyntheticEmailGateError("The approved fixture must contain a JSON object.")

    return context
