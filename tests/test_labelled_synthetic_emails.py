"""Validate the offline evaluation corpus and its evidence."""

import json
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from app.extraction_schemas import TaskExtractionResult
from app.synthetic_email_gate import (
    _APPROVED_FIXTURES,
    SyntheticEmailGateError,
    load_approved_email_context,
)


_PATH = Path(__file__).resolve().parents[1] / "data" / "synthetic_emails" / "labelled_v1.json"
_CORPUS = json.loads(_PATH.read_text(encoding="utf-8"))
_CASES = _CORPUS["cases"]


def test_v1_has_fifty_distinct_cases_with_mixed_task_counts():
    assert _CORPUS["version"] == 1
    assert len(_CASES) == len({case["id"] for case in _CASES}) == 50
    assert len({(c["email_context"]["subject"], c["email_context"]["body"]) for c in _CASES}) == 50
    task_counts = [len(case["expected"]["tasks"]) for case in _CASES]
    assert {0, 1, 2, 3} <= set(task_counts)
    assert {"prompt-injection", "quoted-thread", "ambiguous-owner", "relative-date"} <= {
        tag for case in _CASES for tag in case["tags"]
    }


@pytest.mark.parametrize("case", _CASES, ids=[case["id"] for case in _CASES])
def test_label_schema_and_source_evidence(case):
    email = case["email_context"]
    assert set(email) == {
        "subject", "sender", "to", "cc", "received_at_utc", "received_at_local",
        "timezone", "classification_flags", "body",
    }
    addresses = [email["sender"]["email"], *(email["to"] or []), *(email["cc"] or [])]
    assert all(address.endswith("@example.invalid") for address in addresses)
    utc = datetime.fromisoformat(email["received_at_utc"])
    if email["timezone"] is None:
        assert email["received_at_local"] is None
    else:
        assert utc.astimezone(ZoneInfo(email["timezone"])).isoformat() == email["received_at_local"]
    result = TaskExtractionResult.model_validate_json(json.dumps(case["expected"]))
    source = (email["subject"] or "", email["body"] or "")
    for task in result.tasks:
        for field in ("task", "deadline", "priority"):
            quote = getattr(task.evidence, field)
            if quote is not None:
                assert any(quote in text for text in source)
        owner_quote = task.evidence.owner
        if owner_quote is not None:
            assert owner_quote in addresses or any(owner_quote in text for text in source)


def test_labelled_corpus_cannot_be_sent_as_a_fixture():
    with pytest.raises(SyntheticEmailGateError):
        load_approved_email_context(_PATH.stem)


def test_task103_approved_payloads_contain_only_email_context():
    for case in _CASES:
        context = json.dumps(case["email_context"], ensure_ascii=False, indent=2) + "\n"
        assert _APPROVED_FIXTURES[case["id"]] == sha256(context.encode("utf-8")).hexdigest()
