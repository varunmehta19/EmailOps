"""Test deterministic validation against synthetic email context."""

import json
from datetime import date
from pathlib import Path

import pytest

from app.extraction_evaluation import evaluate
from app.extraction_schemas import TaskExtractionResult
from app.extraction_validation import validate_extraction


_DATA = Path(__file__).resolve().parents[1] / "data" / "synthetic_emails"
_CASES = {
    case["id"]: case
    for filename in ("labelled_v1.json", "task104_holdout.json")
    for case in json.loads((_DATA / filename).read_text(encoding="utf-8"))["cases"]
}


def validate(case_id, *, email=None, fields=None, evidence=None):
    case = _CASES[case_id]
    context = {**case["email_context"], **(email or {})}
    task = case["expected"]["tasks"][0]
    raw = {
        **task,
        "due_date": None,
        "requires_review": False,
        **(fields or {}),
        "evidence": {**task["evidence"], **(evidence or {})},
    }
    result = TaskExtractionResult.model_validate_json(json.dumps({"tasks": [raw]}))
    return validate_extraction(result, json.dumps(context)).tasks[0]


@pytest.mark.parametrize(
    ("case_id", "expected"),
    [
        ("midnight-conversion", date(2026, 12, 13)),
        ("holdout-year-boundary", date(2027, 1, 2)),
        ("holdout-leap-day", date(2028, 2, 29)),
        ("holdout-forward-dated", date(2027, 1, 17)),
        ("renewed-relative-date", date(2026, 12, 11)),
    ],
)
def test_resolves_calendar_day_from_the_correct_message(case_id, expected):
    task = validate(case_id)
    assert task.due_date == expected
    assert task.requires_review is False


@pytest.mark.parametrize("case_id", ["missing-timezone", "renewed-undated"])
def test_removes_a_guessed_date_when_the_source_has_no_anchor(case_id):
    task = validate(case_id, fields={"due_date": "2026-12-12"})
    assert task.due_date is None
    assert task.requires_review is True


def test_ambiguous_numeric_source_does_not_gain_a_date():
    task = validate("ambiguous-date")
    assert task.due_date is None
    assert task.requires_review is True


@pytest.mark.parametrize(
    "body",
    [
        "Lee, export the practice chart tomorrow UTC.",
        "Lee, export the practice chart before tomorrow.",
        "Lee, export the practice chart not tomorrow.",
        "Lee, export the practice chart today or tomorrow.",
        "Lee, export the practice chart tomorrow. Lee, export the practice chart tomorrow.",
    ],
)
def test_leaves_unverified_relative_wording_for_review(body):
    task = validate(
        "midnight-conversion",
        email={"body": body},
        evidence={"task": body.split(".")[0] + ".", "deadline": "tomorrow"},
    )
    assert task.due_date is None
    assert task.requires_review is True


def test_inconsistent_local_timestamp_is_not_used():
    task = validate(
        "midnight-conversion", email={"received_at_local": "2026-12-10T01:30:00+05:30"}
    )
    assert task.due_date is None
    assert task.requires_review is True


def test_evidence_mismatch_adds_review_without_creating_or_removing_tasks():
    task = validate("midnight-conversion", evidence={"task": "Invented action"})
    assert task.title == "Export the practice chart"
    assert task.evidence.task == "Invented action"
    assert task.due_date is None
    assert task.requires_review is True


def test_preserves_semantic_review_even_when_the_date_is_resolved():
    task = validate("holdout-forward-dated", fields={"requires_review": True})
    assert task.due_date == date(2027, 1, 17)
    assert task.requires_review is True


def test_uses_explicit_sender_identity_mapping():
    task = validate(
        "sender-commitment",
        fields={"owner": "robin@example.invalid", "due_date": "2026-12-17"},
        evidence={"owner": "Robin"},
    )
    assert task.owner == "Robin"
    assert task.due_date == date(2026, 12, 17)
    assert task.requires_review is False


def test_does_not_infer_a_name_from_a_recipient_address():
    task = validate(
        "direct-address",
        fields={"owner": "Alex"},
        evidence={"owner": "alex@example.invalid"},
    )
    assert task.owner == "Alex"


def test_uses_exact_metadata_spelling_for_same_address():
    task = validate(
        "direct-address",
        fields={"owner": "ALEX@example.invalid"},
        evidence={"owner": "alex@example.invalid"},
    )
    assert task.owner == "alex@example.invalid"


def test_pilot_report_reproduces_from_archived_synthetic_predictions():
    def read(name):
        return json.loads((_DATA / name).read_text(encoding="utf-8"))

    def parse(value):
        return TaskExtractionResult.model_validate_json(json.dumps(value))

    pilot = read("task105_architecture_pilot.json")
    cases = [attempt["case_id"] for attempt in pilot["attempts"]]
    assert len(set(cases)) == 5
    assert len(cases) <= 6
    references = {case_id: parse(_CASES[case_id]["expected"]) for case_id in cases}
    baseline = read("task103_predictions.json")
    baseline.update(read("task104_benchmark.json")["runs"]["baseline-holdout"]["predictions"])
    assert evaluate(references, {case_id: parse(baseline[case_id]) for case_id in cases}) == (
        pilot["metrics"]["baseline"]
    )
    for name in ("raw", "validated"):
        predictions = {case_id: parse(value) for case_id, value in pilot[f"{name}_predictions"].items()}
        assert evaluate(references, predictions) == pilot["metrics"][name]
