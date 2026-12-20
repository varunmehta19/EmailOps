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
    assert task.priority == "normal"
    assert task.evidence.priority is None
    assert task.requires_review is True


@pytest.mark.parametrize(("phrase", "expected"), [
    ("either 21 December 2026 or 18 December 2026", (date(2026, 12, 18), date(2026, 12, 21))),
    ("tomorrow or in three days", (date(2026, 12, 13), date(2026, 12, 15))),
    ("before 18 December 2026 or 21 December 2026", (date(2026, 12, 17), date(2026, 12, 20))),
])
def test_complete_grounded_options_use_the_earliest_date(phrase, expected):
    task = validate(
        "midnight-conversion",
        email={"body": f"Lee, export the practice chart {phrase}."},
        evidence={"task": "export the practice chart", "deadline": phrase},
    )
    assert task.assessment.deadline_alternatives == expected
    assert task.due_date == expected[0]
    assert not task.assessment.deadline_unclear
    assert not task.assessment.review_reasons
    assert "assessment" not in task.model_dump()


@pytest.mark.parametrize(("phrase", "excerpt"), [
    ("18 December 2026 or 30 February 2027", "18 December 2026 or 30 February 2027"),
    ("between 18 December 2026 and 21 December 2026", "between 18 December 2026 and 21 December 2026"),
    ("18 December 2026 or 21 December 2026", "18 December 2026"),
    ("18 December 2026", "18 December 2026 or 21 December 2026"),
])
def test_incomplete_invalid_or_ungrounded_deadlines_do_not_supply_options(phrase, excerpt):
    task = validate(
        "midnight-conversion",
        email={"body": f"Lee, export the practice chart by {phrase}."},
        evidence={"task": "export the practice chart", "deadline": excerpt},
    )
    assert task.due_date is None
    assert not task.assessment.deadline_alternatives
    assert task.assessment.deadline_unclear
    assert not task.assessment.review_reasons
    assert task.requires_review


def test_alternatives_do_not_leak_across_actions():
    context = {
        **_CASES["midnight-conversion"]["email_context"],
        "body": "Lee, export the chart by tomorrow or Friday. Alex, file the memo by Monday.",
    }
    raw_tasks = [
        {
            "title": title, "owner": owner, "due_date": None, "priority": "normal",
            "requires_review": False,
            "evidence": {"task": title, "owner": owner, "deadline": deadline, "priority": None},
        }
        for title, owner, deadline in (
            ("export the chart", "Lee", "tomorrow or Friday"),
            ("file the memo", "Alex", "Monday"),
        )
    ]
    raw = TaskExtractionResult.model_validate_json(json.dumps({"tasks": raw_tasks}))
    export, memo = validate_extraction(raw, json.dumps(context)).tasks
    assert export.assessment.deadline_alternatives == (date(2026, 12, 13), date(2026, 12, 18))
    assert export.priority == "high"
    assert not export.assessment.explicit_urgency
    assert memo.due_date == date(2026, 12, 14)
    assert not memo.assessment.deadline_alternatives


def test_either_in_grounded_date_options_does_not_make_ownership_ambiguous():
    context = {
        **_CASES["midnight-conversion"]["email_context"],
        "body": "Lee, export the chart by either tomorrow or Friday.",
    }
    raw = TaskExtractionResult.model_validate_json(json.dumps({"tasks": [{
        "title": "Export the chart", "owner": None, "due_date": None,
        "priority": "normal", "requires_review": False,
        "evidence": {
            "task": "export the chart", "owner": None,
            "deadline": "either tomorrow or Friday", "priority": None,
        },
    }]}))
    task = validate_extraction(raw, json.dumps(context), recipient_names={}).tasks[0]
    assert task.owner == "Lee"
    assert len(task.assessment.deadline_alternatives) == 2
    assert not task.assessment.review_reasons


def test_review_and_explicit_priority_metadata_remain_independent():
    task = validate(
        "midnight-conversion",
        email={"body": "Lee, export the practice chart by tomorrow. No rush."},
        evidence={"task": "export the practice chart", "deadline": "tomorrow"},
    )
    assert task.priority == "high"
    assert task.assessment.explicit_non_urgency and not task.assessment.explicit_urgency
    assert not task.assessment.review_reasons

    uncertain = validate(
        "midnight-conversion",
        email={"body": "Someone must urgently export the practice chart."},
        fields={"owner": None},
        evidence={"task": "export the practice chart", "owner": None, "deadline": None},
    )
    assert uncertain.assessment.explicit_urgency
    assert not uncertain.assessment.explicit_non_urgency
    assert uncertain.assessment.review_reasons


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


@pytest.mark.parametrize(("wording", "excerpt", "expected", "priority"), [
    ("today", "today", date(2026, 12, 12), "high"),
    ("by tomorrow", "tomorrow", date(2026, 12, 13), "high"),
    ("in 2 days", "in 2 days", date(2026, 12, 14), "normal"),
    ("in three days", "in three days", date(2026, 12, 15), "normal"),
    ("by Tuesday", "by Tuesday", date(2026, 12, 15), "normal"),
    ("by December 18", "December 18", date(2026, 12, 18), "normal"),
    ("by 2026-12-18", "2026-12-18", date(2026, 12, 18), "normal"),
    ("on 18 December 2026", "18 December 2026", date(2026, 12, 18), "normal"),
    ("before 18 December", "before 18 December", date(2026, 12, 17), "normal"),
    ("before 18 December", "18 December", date(2026, 12, 17), "normal"),
    ("on or before 18 December", "18 December", date(2026, 12, 18), "normal"),
    ("before 1 January 2027", "before 1 January 2027", date(2026, 12, 31), "normal"),
    ("by 11 December 2026", "11 December 2026", date(2026, 12, 11), "high"),
])
def test_resolves_grounded_deadlines_in_current_multiline_body(wording, excerpt, expected, priority):
    task = validate("midnight-conversion", email={
        "body": f"Hi Lee,\n\nPlease export the practice chart {wording}.\n\nThanks!",
    }, fields={"due_date": "2026-12-18"}, evidence={
        "task": "export the practice chart", "deadline": excerpt,
    })
    assert task.due_date == expected
    assert task.priority == priority
    assert task.evidence.priority == (excerpt if priority == "high" else None)
    assert task.requires_review is False


@pytest.mark.parametrize("phrase", [
    "29 February 2027", "03/04/2027", "Monday, 18 December 2026",
    "10 December", "next Friday",
])
def test_clears_a_guessed_value_for_an_ambiguous_or_invalid_date(phrase):
    task = validate("midnight-conversion", email={"body": f"Lee, export the practice chart by {phrase}."},
                    fields={"due_date": "2026-12-18"},
                    evidence={"task": "export the practice chart", "deadline": phrase})
    assert task.due_date is None
    assert task.requires_review


def test_unrelated_date_and_priority_do_not_leak_between_tasks_in_one_sentence():
    raw = {"tasks": [
        {"title": "Check the roster", "owner": "Lee", "due_date": "2026-12-13", "priority": "high",
         "requires_review": False,
         "evidence": {"task": "Lee, check the roster", "owner": "Lee",
                      "deadline": "tomorrow", "priority": "urgent"}},
        {"title": "Post the memo", "owner": "Alex", "due_date": None, "priority": "normal",
         "requires_review": False,
         "evidence": {"task": "Alex, urgently post the memo by tomorrow", "owner": "Alex",
                      "deadline": "tomorrow", "priority": None}},
    ]}
    context = {**_CASES["midnight-conversion"]["email_context"],
               "body": "Lee, check the roster and Alex, urgently post the memo by tomorrow."}
    result = validate_extraction(TaskExtractionResult.model_validate_json(json.dumps(raw)), json.dumps(context))
    first, second = result.tasks
    assert (first.due_date, first.priority, first.requires_review) == (None, "normal", True)
    assert (second.due_date, second.priority, second.requires_review) == (date(2026, 12, 13), "high", False)
    TaskExtractionResult.model_validate_json(result.model_dump_json())


@pytest.mark.parametrize(("body", "expected", "cue"), [
    ("Lee, export the practice chart.", "normal", None),
    ("Lee, export the practice chart. There is no rush.", "low", "no rush"),
    ("Lee, export the practice chart whenever you have time.", "low", "whenever you have time"),
    ("Lee, urgently export the practice chart.", "high", "urgently"),
    ("Lee, export the practice chart. Cancel the earlier urgent request.", "normal", None),
])
def test_derives_priority_from_the_relevant_action(body, expected, cue):
    task = validate("midnight-conversion", email={"body": body},
                    evidence={"task": "export the practice chart", "deadline": None})
    assert (task.priority, task.evidence.priority) == (expected, cue)


def test_near_deadline_takes_precedence_over_no_rush():
    task = validate("midnight-conversion", email={
        "body": "Lee, export the practice chart by tomorrow. There is no rush.",
    }, evidence={"task": "export the practice chart", "deadline": "by tomorrow"})
    assert task.due_date == date(2026, 12, 13)
    assert (task.priority, task.evidence.priority) == ("high", "by tomorrow")


@pytest.mark.parametrize(("wording", "priority", "cue"), [
    ("by 1 December 2026", "high", "by 1 December 2026"),
    ("today", "high", "today"),
    ("in 2 days", "low", "no rush"),
], ids=["overdue", "same-day", "two-days"])
def test_deadline_precedence_over_explicit_non_urgency(wording, priority, cue):
    task = validate("midnight-conversion", email={
        "body": f"Lee, export the practice chart {wording}. There is no rush.",
    }, evidence={"task": "export the practice chart", "deadline": wording})
    assert (task.priority, task.evidence.priority) == (priority, cue)
    assert not task.requires_review


def test_explicit_urgency_remains_high_with_a_distant_deadline():
    task = validate("midnight-conversion", email={
        "body": "Lee, urgently export the practice chart by 20 December 2026.",
    }, evidence={"task": "export the practice chart", "deadline": "by 20 December 2026"})
    assert task.due_date == date(2026, 12, 20)
    assert (task.priority, task.evidence.priority) == ("high", "urgently")
    assert not task.requires_review


def test_conflicting_priority_evidence_without_an_overriding_deadline_requires_review():
    task = validate("midnight-conversion", email={
        "body": "Lee, urgently export the practice chart. There is no rush.",
    }, evidence={"task": "export the practice chart", "deadline": None})
    assert (task.priority, task.evidence.priority) == ("normal", None)
    assert task.requires_review


@pytest.mark.parametrize(("timezone_name", "received_local", "priority"), [
    ("Asia/Kolkata", "2026-12-12T01:30:00+05:30", "high"),
    ("UTC", "2026-12-11T20:00:00+00:00", "normal"),
], ids=["next-day-in-kolkata", "two-days-in-utc"])
def test_priority_uses_email_local_calendar_day_at_same_utc_instant(timezone_name, received_local, priority):
    task = validate("midnight-conversion", email={
        "body": "Lee, export the practice chart by 13 December 2026.",
        "timezone": timezone_name,
        "received_at_local": received_local,
    }, evidence={"task": "export the practice chart", "deadline": "by 13 December 2026"})
    assert task.due_date == date(2026, 12, 13)
    assert task.priority == priority
    assert not task.requires_review


def test_undated_outlook_quote_cannot_borrow_the_current_timestamp():
    task = validate("midnight-conversion", email={"body": (
        "Please proceed.\n\nFrom: Alex\nSent: 10 December 2026, 9:00 AM\nTo: Lee\n"
        "Subject: Earlier request\n\nLee, export the practice chart by tomorrow."
    )}, fields={"due_date": "2026-12-13"}, evidence={
        "task": "export the practice chart", "deadline": "by tomorrow",
    })
    assert task.due_date is None
    assert task.requires_review


def test_crossed_out_action_cannot_drive_priority_or_date():
    task = validate("midnight-conversion", email={
        "body": "[Struck-through content] Lee, urgently export the practice chart by tomorrow. [End struck-through content]",
    }, fields={"due_date": "2026-12-13"}, evidence={
        "task": "export the practice chart", "deadline": "by tomorrow",
    })
    assert task.due_date is None and task.priority == "normal"
    assert task.requires_review


@pytest.mark.parametrize(("case_id", "evidence", "day"), [
    ("revised-owner", {"task": "audit the sample checklist", "deadline": "18 December 2026"}, date(2026, 12, 18)),
    ("renewed-quote", {"task": "Review the staging plan", "deadline": "14 December 2026"}, date(2026, 12, 14)),
    ("forward-adopted", {"deadline": "today"}, date(2026, 12, 11)),
    ("name-in-subject", {"deadline": "The deadline for this inspection is 19 December 2026."}, date(2026, 12, 19)),
    ("link-evidence", {"deadline": "16 December 2026"}, date(2026, 12, 16)),
])
def test_cross_field_and_renewed_deadline_evidence_stays_grounded(case_id, evidence, day):
    task = validate(case_id, evidence=evidence)
    assert task.due_date == day
    assert not task.requires_review


def test_case_only_evidence_is_corrected_to_the_unique_source_spelling():
    task = validate("three-actions", evidence={"task": "Back up the example settings"})
    assert task.evidence.task == "back up the example settings"
    assert task.due_date == date(2026, 12, 11)
    assert not task.requires_review


def test_explicit_offset_can_anchor_a_quoted_deadline():
    task = validate("renewed-relative-date", email={"body": (
        "Lee, the original deadline still applies.\n[Quoted content]\n"
        "Sent: Thu, 10 Dec 2026 23:30:00 -0800\n"
        "Send the sample counts tomorrow.\n[End quoted content]"
    )}, evidence={"task": "Send the sample counts", "deadline": "tomorrow"})
    assert task.due_date == date(2026, 12, 11)
    assert not task.requires_review


def test_conflicting_explicit_mailbox_owner_is_flagged_without_reassigning():
    task = validate("two-owners", fields={"owner": "lee@example.invalid"},
                    evidence={"owner": "Alex"})
    assert task.owner == "lee@example.invalid"
    assert task.requires_review


def test_clears_model_date_for_a_vague_deadline():
    task = validate("midnight-conversion", email={
        "body": "Lee, export the practice chart soon.",
    }, fields={"due_date": "2026-12-13"}, evidence={
        "task": "export the practice chart", "deadline": "soon",
    })
    assert task.due_date is None
    assert task.requires_review


def test_date_only_exclusion_applies_to_spanish_date_wording():
    task = validate("non-english")
    assert task.due_date == date(2026, 12, 15)
    assert not task.requires_review


def test_a_long_action_excerpt_cannot_inherit_the_next_requests_urgency():
    body = "Lee, export the practice chart. Alex, urgently post the inventory report."
    task = validate("midnight-conversion", email={"body": body}, evidence={
        "task": body, "deadline": None,
    })
    assert task.priority == "normal"
    assert task.evidence.priority is None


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
