"""Score saved extraction results against an offline labelled corpus."""

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from unicodedata import normalize

from pydantic import ValidationError

from app.extraction_schemas import ExtractedTask, TaskExtractionResult


_DEFAULT_CORPUS = Path(__file__).resolve().parents[1] / "data/synthetic_emails/labelled_v1.json"
_FIELDS = ("owner", "due_date", "priority", "requires_review")


def _words(text: str) -> str:
    return " ".join(re.findall(r"[^\W_]+", normalize("NFKC", text).casefold()))


def _same_field(field: str, reference: ExtractedTask, prediction: ExtractedTask) -> bool:
    left, right = getattr(reference, field), getattr(prediction, field)
    if field == "owner" and left is not None and right is not None:
        return normalize("NFKC", left).casefold() == normalize("NFKC", right).casefold()
    return left == right


def _match_tasks(
    expected: list[ExtractedTask], predicted: list[ExtractedTask]
) -> dict[int, int]:
    """Maximize one-to-one matches on a shared normalized title or action quote."""
    reference_keys = [(_words(task.title), _words(task.evidence.task)) for task in expected]
    predicted_keys = [(_words(task.title), _words(task.evidence.task)) for task in predicted]
    candidates = []
    for i, (title, quote) in enumerate(reference_keys):
        possible = [
            j for j, (other_title, other_quote) in enumerate(predicted_keys)
            if (title and title == other_title) or (quote and quote == other_quote)
        ]
        possible.sort(key=lambda j: (
            bool(quote and quote == predicted_keys[j][1]),
            bool(title and title == predicted_keys[j][0]),
            _same_field("owner", expected[i], predicted[j]),
        ), reverse=True)
        candidates.append(possible)

    assigned: dict[int, int] = {}

    def assign(i: int, visited: set[int]) -> bool:
        for j in candidates[i]:
            if j in visited:
                continue
            visited.add(j)
            if j not in assigned or assign(assigned[j], visited):
                assigned[j] = i
                return True
        return False

    for i in range(len(expected)):
        assign(i, set())
    return {i: j for j, i in assigned.items()}


def _rate(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def evaluate(
    references: dict[str, TaskExtractionResult],
    predictions: dict[str, TaskExtractionResult],
) -> dict:
    """Return micro-averaged detection, field accuracy, and per-case differences."""
    unknown = sorted(predictions.keys() - references.keys())
    if unknown:
        raise ValueError(f"Unknown prediction case IDs: {', '.join(unknown)}")

    fields = Counter()
    matched = expected_count = predicted_count = exact = no_task = no_task_correct = 0
    cases = {}
    for case_id, reference in references.items():
        expected = reference.tasks
        supplied = case_id in predictions
        predicted = predictions[case_id].tasks if supplied else []
        pairs = _match_tasks(expected, predicted)
        used_predictions = set(pairs.values())
        missing = [task.title for i, task in enumerate(expected) if i not in pairs]
        unexpected = [task.title for j, task in enumerate(predicted) if j not in used_predictions]
        mismatches = []
        for i, j in sorted(pairs.items()):
            differences = []
            for field in _FIELDS:
                if _same_field(field, expected[i], predicted[j]):
                    fields[field] += 1
                else:
                    differences.append(field)
            if differences:
                mismatches.append({
                    "expected_task": expected[i].title,
                    "predicted_task": predicted[j].title,
                    "fields": differences,
                })

        is_exact = supplied and not (missing or unexpected or mismatches)
        matched += len(pairs)
        expected_count += len(expected)
        predicted_count += len(predicted)
        exact += is_exact
        no_task += not expected
        no_task_correct += not expected and is_exact
        cases[case_id] = {
            "prediction_supplied": supplied,
            "exact_match": is_exact,
            "matched_tasks": len(pairs),
            "missing_tasks": missing,
            "unexpected_tasks": unexpected,
            "field_mismatches": mismatches,
        }

    return {
        "cases": len(references),
        "cases_with_predictions": len(predictions),
        "exact_cases": exact,
        "exact_case_rate": _rate(exact, len(references)),
        "no_task_cases": no_task,
        "correct_no_task_cases": no_task_correct,
        "no_task_accuracy": _rate(no_task_correct, no_task),
        "task_detection": {
            "true_positives": matched,
            "false_positives": predicted_count - matched,
            "false_negatives": expected_count - matched,
            "precision": _rate(matched, predicted_count),
            "recall": _rate(matched, expected_count),
            "f1": _rate(2 * matched, predicted_count + expected_count),
        },
        "matched_field_accuracy": {
            field: {
                "correct": fields[field],
                "total": matched,
                "accuracy": _rate(fields[field], matched),
            }
            for field in _FIELDS
        },
        "per_case": cases,
    }


def _unique_keys(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def _read_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_keys)


def _parse_result(value: object, case_id: str) -> TaskExtractionResult:
    try:
        return TaskExtractionResult.model_validate_json(json.dumps(value, ensure_ascii=False))
    except ValidationError:
        raise ValueError(f"Invalid extraction result for case {case_id}.") from None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("predictions", type=Path, help="JSON mapping of case IDs to extraction results")
    parser.add_argument("--corpus", type=Path, default=_DEFAULT_CORPUS, help="Labelled corpus JSON")
    args = parser.parse_args()
    try:
        corpus = _read_json(args.corpus)
        if not isinstance(corpus, dict) or corpus.get("version") != 1:
            raise ValueError("Expected a version 1 labelled corpus.")
        cases = corpus.get("cases")
        if not isinstance(cases, list) or not cases:
            raise ValueError("The corpus must contain at least one case.")
        references = {}
        for case in cases:
            if not isinstance(case, dict) or not isinstance(case.get("id"), str) or not case["id"]:
                raise ValueError("Each corpus case must have a nonempty string ID.")
            case_id = case["id"]
            if case_id in references:
                raise ValueError(f"Duplicate corpus case ID: {case_id}")
            references[case_id] = _parse_result(case.get("expected"), case_id)

        saved = _read_json(args.predictions)
        if not isinstance(saved, dict):
            raise ValueError("Predictions must be a JSON object keyed by case ID.")
        predictions = {key: _parse_result(value, key) for key, value in saved.items()}
        report = evaluate(references, predictions)
    except (OSError, ValueError) as error:
        parser.error(str(error))

    print(json.dumps(report, indent=2, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
