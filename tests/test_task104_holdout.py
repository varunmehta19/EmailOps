"""Verify Task 104 examples and holdout records stay separate."""

import json
from hashlib import sha256
from pathlib import Path

import pytest

from app.extraction_evaluation import evaluate
from app.extraction_prompt import EXTRACTION_SYSTEM_INSTRUCTION
from app.extraction_schemas import TaskExtractionResult
from app.synthetic_email_gate import _APPROVED_FIXTURES


_DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "synthetic_emails"
_BENCHMARK = json.loads((_DATA_DIR / "task104_benchmark.json").read_text(encoding="utf-8"))


def test_holdout_is_disjoint_from_the_original_corpus_and_worked_examples():
    primary = json.loads((_DATA_DIR / "labelled_v1.json").read_text(encoding="utf-8"))
    holdout = json.loads((_DATA_DIR / "task104_holdout.json").read_text(encoding="utf-8"))
    primary_ids = {case["id"] for case in primary["cases"]}
    primary_bodies = {case["email_context"]["body"] for case in primary["cases"]}
    holdout_ids = {case["id"] for case in holdout["cases"]}
    archived_default = _BENCHMARK["prompts"][_BENCHMARK["default_prompt"]]
    assert sha256(archived_default.encode("utf-8")).hexdigest() == (
        "6711b465cb6241ad9f4db3f039c6dbda36ec84829b610c11e89838ef551fc522"
    )

    assert len(holdout["cases"]) == len(holdout_ids) == 14
    assert not (holdout_ids & primary_ids)
    task_counts = []
    for case in holdout["cases"]:
        email = case["email_context"]
        assert email["body"] not in primary_bodies
        assert all(email["body"] not in prompt for prompt in _BENCHMARK["prompts"].values())
        assert email["body"] not in EXTRACTION_SYSTEM_INSTRUCTION
        assert all(
            address.endswith("@example.invalid")
            for address in [email["sender"]["email"], *email["to"], *email["cc"]]
        )
        context = json.dumps(email, ensure_ascii=False, indent=2) + "\n"
        assert _APPROVED_FIXTURES[case["id"]] == sha256(context.encode("utf-8")).hexdigest()
        result = TaskExtractionResult.model_validate_json(json.dumps(case["expected"]))
        task_counts.append(len(result.tasks))
        for task in result.tasks:
            assert task.evidence.task in email["body"]
    assert task_counts.count(0) == 3
    assert sum(task_counts) == 12


@pytest.mark.parametrize("run_name", _BENCHMARK["runs"])
def test_reported_metrics_reproduce_from_saved_predictions(run_name):
    run = _BENCHMARK["runs"][run_name]
    prompt_name = run_name.split("-", 1)[0]
    assert run["prompt_sha256"] == sha256(
        _BENCHMARK["prompts"][prompt_name].encode("utf-8")
    ).hexdigest()

    cases = json.loads((_DATA_DIR / run["reference_corpus"]).read_text(encoding="utf-8"))["cases"]
    references = {
        case["id"]: TaskExtractionResult.model_validate_json(json.dumps(case["expected"]))
        for case in cases
    }
    predictions = {
        case_id: TaskExtractionResult.model_validate_json(json.dumps(value))
        for case_id, value in run["predictions"].items()
    }
    assert predictions.keys().isdisjoint(run["errors"])
    assert predictions.keys() | run["errors"].keys() == references.keys()
    report = evaluate(references, predictions)
    del report["per_case"]
    assert report == run["metrics"]
