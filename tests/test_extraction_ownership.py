"""Source-grounded ownership using synthetic email and model responses."""

import json

import pytest

from app.extraction_schemas import TaskExtractionResult
from app.extraction_validation import validate_extraction


def validate(body, *actions, to=("varun@example.invalid",), subject="Work update",
             sender=None, names=None, owner=None, owner_quote=None, deadline=None, review=True):
    email = {
        "subject": subject, "body": body, "sender": sender or {"name": "Nina Shah", "email": "nina@example.invalid"},
        "to": list(to), "cc": ["cc@example.invalid"],
    }
    parsed = TaskExtractionResult.model_validate({"tasks": [
        {
            "title": action, "owner": owner, "due_date": None, "priority": "normal", "requires_review": review,
            "evidence": {"task": action, "owner": owner_quote, "deadline": deadline, "priority": None},
        }
        for action in actions
    ]})
    return validate_extraction(parsed, json.dumps(email), recipient_names=names or {}).tasks


@pytest.mark.parametrize(("body", "expected", "evidence"), [
    ("Dear Varun, please prepare the report.", "Varun", "Varun"),
    ("hey varun,\nplease prepare the report.", "Varun Patel", "varun"),
    ("Please prepare the report.", "Varun Patel", "varun@example.invalid"),
    ("Dear Varun, Rahul will prepare the report.", "Rahul", "Rahul"),
    ("Dear Varun, please note that Rahul will prepare the report.", "Rahul", "Rahul"),
    ("Dear Varun, I will prepare the report.", "Nina Shah", "I will"),
    ("I’ll prepare the report.", "Nina Shah", "I’ll"),
    ("Please prepare the report, owner: Rahul.", "Rahul", "Rahul"),
    ("Dear Varun,\nI hope you are doing well.\nPlease prepare the report.\nThank you.", "Varun", "Varun"),
])
def test_ownership_precedence_and_exact_evidence(body, expected, evidence):
    # Keep exact spelling from the greeting and canonicalize only when it
    # is matched against a verified display name.
    names = {} if expected == "Varun" else {"varun@example.invalid": "Varun Patel"}
    task, = validate(body, "prepare the report", names=names)
    assert (task.owner, task.evidence.owner, task.requires_review) == (expected, evidence, False)


@pytest.mark.parametrize(("body", "to"), [
    ("Please prepare the report.", ("varun@example.invalid", "jun@example.invalid")),
    ("Please prepare the report.", ()),
    ("Dear team, please prepare the report.", ("varun@example.invalid",)),
    ("Hi Varun, Sam, please prepare the report.", ("varun@example.invalid",)),
    ("Please could someone prepare the report.", ("varun@example.invalid",)),
    ("Rahul or Priya will prepare the report.", ("varun@example.invalid",)),
    ("Rahul will prepare the report, owner: Priya.", ("varun@example.invalid",)),
    ("We will prepare the report.", ("varun@example.invalid",)),
])
def test_ambiguous_ownership_stays_unresolved(body, to):
    task, = validate(body, "prepare the report", to=to, owner="Varun", owner_quote="varun@example.invalid")
    assert task.owner is None and task.evidence.owner is None and task.requires_review


def test_no_name_is_invented_from_an_address_or_selected_from_cc():
    task, = validate("Please prepare the report.", "prepare the report", names={"cc@example.invalid": "CC Person"})
    assert task.owner == task.evidence.owner == "varun@example.invalid"


def test_sender_email_is_used_if_its_display_name_is_absent():
    task, = validate("I'll prepare the report.", "prepare the report", sender={"email": "n.s@example.invalid"})
    assert task.owner == "n.s@example.invalid" and task.evidence.owner == "I'll"


def test_multiple_task_assignees_are_scoped_to_each_clause():
    tasks = validate(
        "Dear Varun, Rahul will prepare the report and Priya will submit the slides.",
        "prepare the report", "submit the slides",
    )
    assert [(task.owner, task.evidence.owner) for task in tasks] == [("Rahul", "Rahul"), ("Priya", "Priya")]
    assert all(task.requires_review for task in tasks)  # Existing review reason is unknown.


def test_explicit_owner_overrides_an_incorrect_model_owner_and_greeting():
    task, = validate("Dear Varun, Rahul will prepare the report.", "prepare the report",
                     owner="Varun", owner_quote="Varun", review=False)
    assert task.owner == task.evidence.owner == "Rahul"


@pytest.mark.parametrize("deadline", [None, "next week"])
def test_vague_deadline_and_conditional_review_are_preserved(deadline):
    task, = validate("Dear Varun, please prepare the report by next week. If feedback arrives, revise it.",
                     "prepare the report", deadline=deadline)
    assert task.owner == "Varun" and task.requires_review and task.due_date is None


def test_provided_review_is_preserved_when_ownership_was_already_resolved():
    task, = validate("Dear Varun, please prepare the report.", "prepare the report", owner="Varun", owner_quote="Varun")
    assert task.owner == "Varun" and task.requires_review


def test_unexplained_review_in_a_multi_sentence_context_is_retained():
    task, = validate("Dear Varun, please prepare the report. Legal has some concerns.", "prepare the report")
    assert task.owner == "Varun" and task.requires_review


def test_quote_does_not_borrow_the_outer_greeting_or_sender():
    task, = validate("Dear Varun, FYI.\n[Quoted content]\nI will prepare the report.\n[End quoted content]",
                     "prepare the report")
    assert task.owner is None and task.requires_review


def test_current_task_uses_its_greeting_instead_of_a_quoted_assignment():
    task, = validate("Dear Varun, please prepare the report.\n[Quoted content]\nLee will check the inventory.",
                     "prepare the report")
    assert task.owner == "Varun" and task.requires_review


def test_renewed_forwarded_commitment_uses_the_original_author():
    source = "From: Maya Chen <maya@example.invalid>"
    task, = validate(
        f"Dear Varun, the original assignment still applies.\n{source}\n"
        "Sent: 11 December 2026\nTo: Asha\nSubject: Report\n\nI'll prepare the report.",
        "prepare the report", subject="Fwd: Report",
    )
    assert (task.owner, task.evidence.owner, task.requires_review) == ("Maya Chen", source, True)


def test_unguarded_forward_cannot_use_forwarders_to_metadata():
    task, = validate("Please prepare the report.", "prepare the report", subject="Fwd: Report")
    assert task.owner is None and task.requires_review
