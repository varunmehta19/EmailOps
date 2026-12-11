"""Unit tests for structured task extraction schemas."""

import json
from datetime import date

import pytest
from pydantic import ValidationError

from app.extraction_schemas import TaskExtractionResult


@pytest.fixture
def valid_task():
    return {
        "title": "Submit the project report",
        "owner": "Varun",
        "due_date": "2026-12-14",
        "priority": "high",
        "evidence": {
            "task": "Please submit the project report",
            "owner": "Varun",
            "deadline": "by Monday, 14 December",
            "priority": "This is urgent",
        },
        "requires_review": False,
    }


def validate_task(task):
    return TaskExtractionResult.model_validate_json(
        json.dumps({"tasks": [task]})
    )


def test_valid_task(valid_task):
    result = validate_task(valid_task)

    assert len(result.tasks) == 1
    assert result.tasks[0].due_date == date(2026, 12, 14)
    assert result.tasks[0].priority == "high"


def test_multiple_tasks(valid_task):
    result = TaskExtractionResult.model_validate_json(
        json.dumps({"tasks": [valid_task, valid_task]})
    )

    assert len(result.tasks) == 2


def test_no_tasks():
    result = TaskExtractionResult.model_validate_json(
        '{"tasks": []}'
    )

    assert result.tasks == []


def test_unknown_optional_values(valid_task):
    valid_task["owner"] = None
    valid_task["due_date"] = None
    valid_task["priority"] = "normal"
    valid_task["evidence"]["owner"] = None
    valid_task["evidence"]["deadline"] = None
    valid_task["evidence"]["priority"] = None
    valid_task["requires_review"] = True

    result = validate_task(valid_task)

    assert result.tasks[0].owner is None
    assert result.tasks[0].due_date is None
    assert result.tasks[0].requires_review is True


@pytest.mark.parametrize(
    "field,value",
    [
        ("title", ""),
        ("title", "   "),
        ("title", "a" * 256),
        ("owner", "a" * 256),
        ("due_date", "2026-02-30"),
        ("due_date", "tomorrow"),
        ("priority", "urgent"),
        ("requires_review", "false"),
        ("evidence", None),
    ],
)
def test_invalid_field(valid_task, field, value):
    valid_task[field] = value

    with pytest.raises(ValidationError):
        validate_task(valid_task)


@pytest.mark.parametrize(
    "field",
    ["task", "owner", "deadline", "priority"],
)
def test_missing_supporting_evidence(valid_task, field):
    valid_task["evidence"][field] = None

    with pytest.raises(ValidationError):
        validate_task(valid_task)


def test_unexpected_field(valid_task):
    valid_task["unexpected_field"] = "invalid"

    with pytest.raises(ValidationError):
        validate_task(valid_task)


def test_missing_required_field(valid_task):
    del valid_task["title"]

    with pytest.raises(ValidationError):
        validate_task(valid_task)


def test_malformed_json():
    with pytest.raises(ValidationError):
        TaskExtractionResult.model_validate_json(
            '{"tasks": [}'
        )


def test_json_schema_generation():
    schema = TaskExtractionResult.model_json_schema()

    assert schema["type"] == "object"
    assert schema["properties"]["tasks"]["type"] == "array"
    assert "tasks" in schema["required"]
