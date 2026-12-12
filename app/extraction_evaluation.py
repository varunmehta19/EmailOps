"""Score saved extraction results against an offline labelled corpus."""

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from unicodedata import normalize

from pydantic import ValidationError

from app.extraction_schemas import ExtractedTask, TaskExtractionResult


_DEFAULT_CORPUS = Path(__file__).resolve().parents[1] / "data/synthetic_emails/labelled_v1.json"
_FIELDS = ("owner", "due_date", "priority", "requires_review")
_ARTICLES = {"a", "an", "the"}
_ACTION_TOKEN = re.compile(r"[^\W_]+(?:[./@_'’:-][^\W_]+)*|[-+&%#=<>]")
_PERSON_NAME = re.compile(r"[^\W\d_]+(?:[ '-][^\W\d_]+)*")
_MAILBOX = re.compile(r"([^\s@<>]+)@([^\s@<>]+\.[^\s@<>]+)")
_NAMED_HEADER = re.compile(r"^(?:From|To|Cc):\s*([^\n<>:]+?)\s*<([^\n<>]+)>\s*$", re.M | re.I)
_EVENT_NOUNS = {"meeting", "session", "workshop", "briefing", "call", "training", "review"}


def _words(text: str) -> str:
    return " ".join(re.findall(r"[^\W_]+", normalize("NFKC", text).casefold()))


def _same_field(field: str, reference: ExtractedTask, prediction: ExtractedTask) -> bool:
    left, right = getattr(reference, field), getattr(prediction, field)
    if field == "owner" and left is not None and right is not None:
        return normalize("NFKC", left).casefold() == normalize("NFKC", right).casefold()
    return left == right


def _identity_key(value: str) -> str:
    return " ".join(normalize("NFKC", value).casefold().split())


def _owner_aliases(context: dict) -> dict[str, set[str]]:
    """Use display names and literal address stems; retain collisions."""
    aliases = defaultdict(set)
    people = [context.get("sender")]
    for field in ("to", "cc", "bcc"):
        recipients = context.get(field)
        if isinstance(recipients, list):
            people.extend(recipients)
    body = context.get("body")
    if isinstance(body, str):
        people.extend(
            {"name": name, "email": address} for name, address in _NAMED_HEADER.findall(body)
        )
    for person in people:
        address = person.get("email") if isinstance(person, dict) else person
        if not isinstance(address, str):
            continue
        address = _identity_key(address)
        mailbox = _MAILBOX.fullmatch(address)
        if not mailbox:
            continue
        aliases[address].add(address)
        stem = mailbox[1].replace(".", " ")
        name = person.get("name") if isinstance(person, dict) else None
        for label in (stem, _identity_key(name) if isinstance(name, str) else ""):
            if _PERSON_NAME.fullmatch(label):
                aliases[label].add(address)
                aliases[label.split()[0]].add(address)
    return aliases


def _same_owner(left: str | None, right: str | None, aliases: dict[str, set[str]]) -> bool:
    if left is None or right is None:
        return left == right
    left, right = _identity_key(left), _identity_key(right)
    if left == right:
        return True
    left_matches, right_matches = aliases.get(left, set()), aliases.get(right, set())
    return len(left_matches) == 1 and left_matches == right_matches


def _action_tokens(text: str) -> tuple[str, ...]:
    tokens = _ACTION_TOKEN.findall(_identity_key(text))
    if tokens and tokens[0] == "please":
        tokens = tokens[1:]
    # Keep a trailing article token, such as the identifier in "check plan A".
    return tuple(token for index, token in enumerate(tokens)
                 if token not in _ARTICLES or index == len(tokens) - 1)


def _offsets(longer: tuple[str, ...], shorter: tuple[str, ...]) -> set[int]:
    width = len(shorter)
    if not width:
        return set()
    return {
        i for i in range(len(longer) - width + 1) if longer[i:i + width] == shorter
    }


def _match_tasks_with_context(
    expected: list[ExtractedTask], predicted: list[ExtractedTask], context: dict,
    *, conservative: bool,
) -> tuple[dict[int, int], dict[tuple[int, int], str], bool]:
    """Match the normalized action scope; use grounded evidence to distinguish duplicates."""
    sources = [
        _action_tokens(source) for field in ("subject", "body")
        if isinstance(source := context.get(field), str)
    ]

    def describe(task: ExtractedTask) -> tuple:
        title = _action_tokens(task.title)
        quote = _action_tokens(task.evidence.task)
        positions = {
            (section, start) for section, source in enumerate(sources)
            for start in _offsets(source, quote)
        }
        anchors = {
            (section, start + offset) for section, start in positions
            for offset in _offsets(quote, title)
        }
        return title, quote if positions else (), anchors, positions

    reference = [describe(t) for t in expected]
    prediction = [describe(t) for t in predicted]
    candidates = []
    scope = {}
    ambiguous = False
    for i, (title, quote, anchors, positions) in enumerate(reference):
        ranked = []
        for j, (other_title, other_quote, other_anchors, other_positions) in enumerate(prediction):
            if not title or not other_title:
                continue
            shared = bool(anchors & other_anchors)
            if title == other_title and anchors and other_anchors and not shared:
                # Distinct, independently sourced instances of the same action label.
                continue
            same_evidence = bool(quote and quote == other_quote)
            if title == other_title:
                decision = "complete"
                strength = 4 if same_evidence else 3 if shared else 2
            elif conservative:
                continue
            else:
                shorter = min((title, other_title), key=len)
                anchored = {
                    (section, start + offset) for section, start in positions
                    for offset in _offsets(quote, shorter)
                }
                other_anchored = {
                    (section, start + offset) for section, start in other_positions
                    for offset in _offsets(other_quote, shorter)
                }
                decision = _compare_scope(
                    title, other_title, same_evidence or bool(anchored & other_anchored),
                    bool(other_quote), sources, expected[i], predicted[j],
                )
                if decision is None:
                    continue
                strength = int(decision == "complete")
            scope[i, j] = decision
            ranked.append((strength, j))
        ranked.sort(key=lambda pair: -pair[0])
        ambiguous |= len(ranked) > 1 and ranked[0][0] == ranked[1][0]
        candidates.append([j for _, j in ranked])
    return _assign_tasks(candidates, prefer_free=True), scope, ambiguous


def _compare_scope(
    left: tuple[str, ...], right: tuple[str, ...], same_evidence: bool, prediction_grounded: bool,
    sources: list[tuple[str, ...]], reference: ExtractedTask, prediction: ExtractedTask,
) -> str | None:
    # Shared evidence can link alternate descriptions, but it cannot erase an action.
    if not same_evidence and not (
        prediction_grounded and any(_offsets(source, left) for source in sources)
    ):
        return None
    shorter, longer = sorted((left, right), key=len)
    if "and" in longer and len(shorter) >= 2 and longer[-len(shorter):] == shorter:
        prefix = longer[:-len(shorter)]
        if (prefix[-1:] == ("and",) and len(prefix) >= 2
                and not {"not", "never", "without", "cancel", "instead"} & set(prefix)):
            return "incomplete"
    if not same_evidence:
        return None
    if longer[:len(shorter)] == shorter and len(shorter) >= 2:
        suffix = longer[len(shorter):]
        if suffix[:1] == ("for",) and suffix[-1] in _EVENT_NOUNS:
            if not {"and", "or", "without", "not", "instead"} & set(suffix):
                return "complete"
        for task in (reference, prediction):
            deadline = _action_tokens(task.evidence.deadline or "")
            if suffix and suffix in (deadline, deadline[1:] if deadline[:1] == ("by",) else ()):
                return "complete"
    # A reassignment can refer to an earlier task. Its evidence and overlapping
    # action term support detection, while the underlying scope still needs review.
    if right[:2] == ("take", "over") and left[0] in right[2:] and any(
        _offsets(source, left) for source in sources
    ):
        return "uncertain"
    return None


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

    return _assign_tasks(candidates)


def _assign_tasks(candidates: list[list[int]], *, prefer_free: bool = False) -> dict[int, int]:
    assigned: dict[int, int] = {}

    def assign(i: int, visited: set[int]) -> bool:
        if prefer_free:
            for j in candidates[i]:
                if j not in assigned and j not in visited:
                    assigned[j] = i
                    return True
        for j in candidates[i]:
            if j in visited:
                continue
            visited.add(j)
            if j not in assigned or assign(assigned[j], visited):
                assigned[j] = i
                return True
        return False

    # Resolve single-candidate rows first so a weaker alternative cannot take
    # their only available grounded match.
    order = range(len(candidates))
    if prefer_free:
        order = sorted(order, key=lambda i: len(candidates[i]))
    for i in order:
        assign(i, set())
    return {i: j for j, i in assigned.items()}


def _rate(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def evaluate(
    references: dict[str, TaskExtractionResult],
    predictions: dict[str, TaskExtractionResult],
    *,
    contexts: dict[str, dict] | None = None,
    conservative: bool = False,
) -> dict:
    """Score results, using the original strict matcher unless contexts are supplied."""
    unknown = sorted(predictions.keys() - references.keys())
    if unknown:
        raise ValueError(f"Unknown prediction case IDs: {', '.join(unknown)}")

    fields = Counter()
    matched = expected_count = predicted_count = exact = no_task = no_task_correct = complete = 0
    cases = {}
    for case_id, reference in references.items():
        expected = reference.tasks
        supplied = case_id in predictions
        predicted = predictions[case_id].tasks if supplied else []
        context = (contexts or {}).get(case_id, {})
        if contexts is None:
            pairs = _match_tasks(expected, predicted)
        else:
            pairs, scope, ambiguous = _match_tasks_with_context(
                expected, predicted, context, conservative=conservative,
            )
            aliases = _owner_aliases(context)
        used_predictions = set(pairs.values())
        missing = [task.title for i, task in enumerate(expected) if i not in pairs]
        unexpected = [task.title for j, task in enumerate(predicted) if j not in used_predictions]
        mismatches = []
        for i, j in sorted(pairs.items()):
            differences = []
            for field in _FIELDS:
                if contexts is not None and field == "owner":
                    same = _same_owner(expected[i].owner, predicted[j].owner, aliases)
                else:
                    same = _same_field(field, expected[i], predicted[j])
                if same:
                    fields[field] += 1
                else:
                    differences.append(field)
            if differences:
                mismatches.append({
                    "expected_task": expected[i].title,
                    "predicted_task": predicted[j].title,
                    "fields": differences,
                })

        scope_differences = [] if contexts is None or conservative else [
            {"expected_task": expected[i].title, "predicted_task": predicted[j].title, "scope": scope[i, j]}
            for i, j in sorted(pairs.items()) if scope[i, j] != "complete"
        ]
        complete += len(pairs) - len(scope_differences)
        is_exact = supplied and not (missing or unexpected or mismatches or scope_differences)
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
        if contexts is not None:
            review = []
            if missing and unexpected:
                review.append("Unpaired reference and prediction; check action wording and scope.")
            if ambiguous:
                review.append("Multiple equally supported matches for a normalized action title.")
            if any("owner" in difference["fields"] for difference in mismatches):
                review.append("Different owner values; check identity and assignment in the source.")
            if any(item["scope"] == "uncertain" for item in scope_differences):
                review.append("Detected action refers to an earlier assignment; verify full scope.")
            cases[case_id]["manual_assessment"] = review
            if not conservative:
                cases[case_id]["scope_differences"] = scope_differences

    report = {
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
    if contexts is not None and not conservative:
        report["complete_action_scope"] = {
            "correct": complete, "total": matched, "accuracy": _rate(complete, matched),
        }
    return report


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
    parser.add_argument("--compare", action="store_true", help="Show strict and context-aware scores")
    args = parser.parse_args()
    try:
        corpus = _read_json(args.corpus)
        if not isinstance(corpus, dict) or corpus.get("version") != 1:
            raise ValueError("Expected a version 1 labelled corpus.")
        cases = corpus.get("cases")
        if not isinstance(cases, list) or not cases:
            raise ValueError("The corpus must contain at least one case.")
        references = {}
        contexts = {}
        for case in cases:
            if not isinstance(case, dict) or not isinstance(case.get("id"), str) or not case["id"]:
                raise ValueError("Each corpus case must have a nonempty string ID.")
            case_id = case["id"]
            if case_id in references:
                raise ValueError(f"Duplicate corpus case ID: {case_id}")
            references[case_id] = _parse_result(case.get("expected"), case_id)
            if isinstance(case.get("email_context"), dict):
                contexts[case_id] = case["email_context"]

        saved = _read_json(args.predictions)
        if not isinstance(saved, dict):
            raise ValueError("Predictions must be a JSON object keyed by case ID.")
        predictions = {key: _parse_result(value, key) for key, value in saved.items()}
        report = evaluate(references, predictions)
        if args.compare:
            report = {
                "strict": report,
                "conservative": evaluate(references, predictions, contexts=contexts, conservative=True),
                "improved": evaluate(references, predictions, contexts=contexts),
            }
    except (OSError, ValueError) as error:
        parser.error(str(error))

    print(json.dumps(report, indent=2, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
