"""Exercise offline task matching, scoring, and evaluation input validation."""

import json
import sys
from datetime import date

import pytest

from app.extraction_evaluation import evaluate, main
from app.extraction_schemas import ExtractedTask, TaskEvidence, TaskExtractionResult


def task(title, quote, *, owner=None, due=None, priority="normal", review=False):
    return ExtractedTask(
        title=title,
        owner=owner,
        due_date=due,
        priority=priority,
        requires_review=review,
        evidence=TaskEvidence(
            task=quote,
            owner=owner,
            deadline=due.isoformat() if due else None,
            priority=priority if priority != "normal" else None,
        ),
    )


def result(*tasks):
    return TaskExtractionResult(tasks=list(tasks))


def test_micro_detection_and_fields_are_separate():
    first = task("Check labels", "Check the sample labels.", owner="Alex", due=date(2026, 12, 14))
    second = task("Send notes", "Send notes.")
    changed = task(
        "CHECK LABELS!", "Review sample labels", owner="alex", due=date(2026, 12, 15),
        priority="high", review=True,
    )
    unexpected = task("Archive screenshots", "Archive screenshots.")
    report = evaluate(
        {"multiple": result(first, second), "quiet": result(), "unrun": result(second)},
        {"multiple": result(changed, unexpected), "quiet": result()},
    )

    assert report["task_detection"] == {
        "true_positives": 1, "false_positives": 1, "false_negatives": 2,
        "precision": 0.5, "recall": 1 / 3, "f1": 0.4,
    }
    assert report["exact_cases"] == report["correct_no_task_cases"] == 1
    assert report["cases_with_predictions"] == 2
    assert report["matched_field_accuracy"]["owner"]["accuracy"] == 1.0
    assert report["matched_field_accuracy"]["due_date"]["accuracy"] == 0.0
    details = report["per_case"]["multiple"]
    assert details["missing_tasks"] == ["Send notes"]
    assert details["unexpected_tasks"] == ["Archive screenshots"]
    assert details["field_mismatches"][0]["fields"] == ["due_date", "priority", "requires_review"]


def test_matching_can_reassign_a_candidate_to_avoid_a_missed_task():
    references = result(task("Second", "Shared action"), task("First", "Shared action"))
    predictions = result(task("Second", "Shared action"), task("Second", "Other excerpt"))

    report = evaluate({"case": references}, {"case": predictions})

    assert report["task_detection"]["true_positives"] == 2
    assert report["per_case"]["case"]["exact_match"]


def test_rephrased_title_can_match_evidence_but_duplicate_is_extra():
    reference = result(task("Archive the report", "Please archive the report."))
    relabelled = task("File the report", "Please archive the report!")

    report = evaluate({"case": reference}, {"case": result(relabelled, relabelled)})

    assert report["task_detection"]["true_positives"] == 1
    assert report["task_detection"]["false_positives"] == 1
    assert report["matched_field_accuracy"]["due_date"]["accuracy"] == 1.0


def test_missing_empty_case_is_not_an_explicit_empty_prediction():
    report = evaluate({"missing": result(), "empty": result()}, {"empty": result()})

    assert report["no_task_accuracy"] == 0.5
    assert report["exact_case_rate"] == 0.5
    assert report["task_detection"]["f1"] is None
    assert report["matched_field_accuracy"]["owner"]["accuracy"] is None
    assert report["per_case"]["missing"]["prediction_supplied"] is False


def test_unknown_prediction_case_is_rejected():
    with pytest.raises(ValueError, match="Unknown prediction case IDs: unknown"):
        evaluate({"known": result()}, {"unknown": result()})


def test_cli_reads_saved_predictions_and_emits_json(tmp_path, monkeypatch, capsys):
    corpus = tmp_path / "corpus.json"
    predictions = tmp_path / "predictions.json"
    value = result(task("Send notes", "Send notes.", due=date(2026, 12, 14))).model_dump(mode="json")
    corpus.write_text(
        json.dumps({"version": 1, "cases": [{"id": "case", "expected": value}]}),
        encoding="utf-8",
    )
    predictions.write_text(json.dumps({"case": value}), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["evaluate", str(predictions), "--corpus", str(corpus)])

    assert main() == 0

    assert json.loads(capsys.readouterr().out)["exact_case_rate"] == 1.0


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ('{"case":{"tasks":[]},"case":{"tasks":[]}}', "Duplicate JSON key: case"),
        ('{"case":{"tasks":null}}', "Invalid extraction result for case case"),
        ('{"other":{"tasks":[]}}', "Unknown prediction case IDs: other"),
    ],
)
def test_cli_rejects_invalid_predictions(tmp_path, monkeypatch, capsys, payload, message):
    corpus = tmp_path / "corpus.json"
    predictions = tmp_path / "predictions.json"
    corpus.write_text('{"version":1,"cases":[{"id":"case","expected":{"tasks":[]}}]}', encoding="utf-8")
    predictions.write_text(payload, encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["evaluate", str(predictions), "--corpus", str(corpus)])

    with pytest.raises(SystemExit) as error:
        main()

    assert error.value.code == 2
    assert message in capsys.readouterr().err
