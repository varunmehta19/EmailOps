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


def compare(expected, predicted, **context):
    return evaluate({"case": expected}, {"case": predicted}, contexts={"case": context})


def test_context_matching_accepts_articles_and_shorter_grounded_evidence():
    ref = result(task("Prepare monthly sales report", "Please prepare the monthly sales report by Friday."))
    prediction = result(task(" PREPARE the monthly sales report! ", "prepare the monthly sales report"))
    strict = evaluate({"case": ref}, {"case": prediction})
    improved = compare(ref, prediction, body="Please prepare the monthly sales report by Friday.")

    assert strict["exact_cases"] == 0
    assert improved["exact_cases"] == 1


@pytest.mark.parametrize("different", [
    "Do not prepare and submit the presentation",
    "Prepare and submit the agenda",
])
def test_shared_evidence_cannot_erase_changes_in_action_scope(different):
    quote = "Please prepare and submit the presentation."
    ref = result(task("Prepare and submit the presentation", quote))
    prediction = result(task(different, quote))
    improved = compare(ref, prediction, body=quote)

    assert improved["task_detection"]["true_positives"] == 0
    assert improved["task_detection"]["false_negatives"] == 1
    assert improved["task_detection"]["false_positives"] == 1
    assert improved["per_case"]["case"]["manual_assessment"]


def test_detects_partial_action_without_awarding_complete_scope():
    quote = "Please prepare and submit the presentation."
    ref = result(task("Prepare and submit the presentation", quote))
    prediction = result(task("Submit the presentation", quote))
    score = compare(ref, prediction, body=quote)
    assert score["task_detection"]["true_positives"] == 1
    assert score["complete_action_scope"] == {"correct": 0, "total": 1, "accuracy": 0.0}
    assert score["exact_cases"] == 0


def test_grounded_event_context_can_preserve_complete_scope():
    quote = "Prepare a synthetic demo for the practice meeting."
    ref = result(task("Prepare a synthetic demo", quote))
    prediction = result(task("Prepare a synthetic demo for the practice meeting", quote))
    strict = evaluate({"case": ref}, {"case": prediction})
    conservative = evaluate(
        {"case": ref}, {"case": prediction}, contexts={"case": {"body": quote}}, conservative=True,
    )
    assert strict["exact_cases"] == 1
    assert conservative["exact_cases"] == 0
    assert compare(ref, prediction, body=quote)["exact_cases"] == 1
    shorter = result(task("Prepare a synthetic demo for the practice meeting", "Prepare a synthetic demo"))
    assert compare(ref, shorter, body=quote)["exact_cases"] == 1


def test_grounded_deadline_can_be_additional_title_context():
    quote = "Please submit the intake form today."
    ref = result(task("Submit the intake form", quote)).tasks[0]
    ref.evidence.deadline = "today"
    observed = task("Submit the intake form today", "submit the intake form today")
    assert compare(result(ref), result(observed), body=quote)["exact_cases"] == 1


def test_shared_quote_does_not_match_different_actions_with_the_same_object():
    quote = "Review the document. Do not delete the document."
    ref = result(task("Review the document", quote))
    prediction = result(task("Delete the document", quote))
    assert compare(ref, prediction, body=quote)["task_detection"]["true_positives"] == 0


def test_grounded_reassignment_is_detected_but_flagged_for_scope_review():
    quote = "Lee, take over the safety inspection from Alex."
    ref = result(task("Inspect the safety equipment", quote))
    prediction = result(task("Take over the safety inspection", quote))
    assert compare(ref, prediction, body=quote)["task_detection"]["true_positives"] == 0
    ref = result(task("Audit the equipment", "Lee, take over the equipment audit from Alex."))
    prediction = result(task("Take over the equipment audit", ref.tasks[0].evidence.task))
    report = compare(ref, prediction, body=ref.tasks[0].evidence.task + "\nAlex, audit the equipment.")
    assert report["task_detection"]["true_positives"] == 1
    assert report["exact_cases"] == 0
    assert report["per_case"]["case"]["scope_differences"][0]["scope"] == "uncertain"


@pytest.mark.parametrize(("owner", "predicted", "context", "correct"), [
    ("David", "David Wilson", {"sender": {"name": "David Wilson", "email": "dw@example.invalid"}}, True),
    ("Alex", "alex@example.invalid", {"to": ["alex@example.invalid"]}, True),
    ("Alex", "Alex Morgan", {"body": "To: Alex Morgan <alex@example.invalid>"}, True),
    ("David", "David Wilson", {"body": "David Wilson will send the notes."}, False),
    ("David", "David Wilson", {
        "sender": {"name": "David Wilson", "email": "dw@example.invalid"},
        "cc": [{"name": "David Chen", "email": "dc@example.invalid"}],
    }, False),
    ("Alex", "Lee", {"to": ["alex@example.invalid", "lee@example.invalid"]}, False),
])
def test_owner_equivalence_requires_a_unique_source_identity(owner, predicted, context, correct):
    ref = result(task("Send notes", "Send notes.", owner=owner))
    prediction = result(task("Send notes", "Send notes.", owner=predicted))
    score = compare(ref, prediction, **context)

    assert score["matched_field_accuracy"]["owner"]["correct"] == int(correct)
    assert bool(score["per_case"]["case"]["manual_assessment"]) is not correct


def test_grounded_excerpts_keep_repeated_action_titles_paired_one_to_one():
    first = task("Review report", "Alex, review the report by Friday.", owner="Alex")
    second = task("Review report", "Priya, review the report by Monday.", owner="Priya")
    shorter = task("Review the report", "review the report by Monday", owner="Priya")
    report = compare(
        result(first, second), result(shorter, first, first),
        body=first.evidence.task + "\n" + second.evidence.task,
    )

    assert report["task_detection"]["true_positives"] == 2
    assert report["task_detection"]["false_positives"] == 1
    assert report["matched_field_accuracy"]["owner"]["correct"] == 2
    assert report["per_case"]["case"]["manual_assessment"]


def test_partially_overlapping_excerpts_can_ground_the_same_action():
    ref = result(task("Review report", "Alex, review the report"))
    prediction = result(task("Review the report", "review the report by Friday"))

    assert compare(
        ref, prediction, body="Alex, review the report by Friday."
    )["exact_cases"] == 1


def test_cli_compare_reports_original_and_context_scores(tmp_path, monkeypatch, capsys):
    corpus = tmp_path / "corpus.json"
    predictions = tmp_path / "predictions.json"
    expected = result(task("Send notes", "Send notes.", owner="David"))
    observed = result(task("Send the notes", "Send notes.", owner="David Wilson"))
    corpus.write_text(json.dumps({"version": 1, "cases": [{
        "id": "case",
        "email_context": {"sender": {"name": "David Wilson", "email": "david@example.invalid"}},
        "expected": expected.model_dump(mode="json"),
    }]}), encoding="utf-8")
    predictions.write_text(json.dumps({"case": observed.model_dump(mode="json")}), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["evaluate", str(predictions), "--corpus", str(corpus), "--compare"])

    assert main() == 0
    scores = json.loads(capsys.readouterr().out)
    assert scores["strict"]["exact_cases"] == 0
    assert scores["improved"]["exact_cases"] == 1
