"""Verify that only approved synthetic fixtures reach the Gemini transport."""

from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from google.genai import errors, types

from app import synthetic_email_gate
from app.extraction_prompt import EXTRACTION_SYSTEM_INSTRUCTION, ExtractionPrompt
from app.gemini_extractor import GeminiExtractor
from app.synthetic_email_gate import SyntheticEmailGateError


_CASE_ID = "synthetic-handoff"
_CONTEXT = (
    '{\n'
    '  "subject": "Synthetic handoff",\n'
    '  "body": "Please send the café checklist to alex@example.invalid."\n'
    '}'
)


def test_task100_approved_fixture_passes_gate_without_transport():
    context = synthetic_email_gate.load_approved_email_context("task100-qa-handoff")

    assert "Fictional QA handoff" in context
    assert "coordinator@example.invalid" in context


@pytest.fixture
def fixture_directory(tmp_path, monkeypatch):
    directory = tmp_path / "synthetic_emails"
    directory.mkdir()
    monkeypatch.setattr(synthetic_email_gate, "_FIXTURE_DIRECTORY", directory)
    return directory


def approve_context(monkeypatch, context=_CONTEXT, case_id=_CASE_ID):
    digest = sha256(context.encode("utf-8")).hexdigest()
    monkeypatch.setattr(synthetic_email_gate, "_APPROVED_FIXTURES", {case_id: digest})


def empty_task_response():
    return types.GenerateContentResponse(
        candidates=[
            types.Candidate(
                content=types.Content(parts=[types.Part(text='{"tasks": []}')]),
                finish_reason=types.FinishReason.STOP,
            )
        ]
    )


def test_approved_fixture_sends_verified_context_and_trusted_instruction(
    fixture_directory, monkeypatch
):
    approve_context(monkeypatch)
    file_path = fixture_directory / f"{_CASE_ID}.json"
    file_path.write_bytes(_CONTEXT.replace("\n", "\r\n").encode("utf-8"))
    transport = Mock(return_value=empty_task_response())

    assert GeminiExtractor(transport, model="synthetic-test").extract(_CASE_ID).tasks == []

    transport.assert_called_once()
    sent = transport.call_args.kwargs
    assert sent["contents"] == _CONTEXT
    assert sent["config"].system_instruction == EXTRACTION_SYSTEM_INSTRUCTION


def test_unapproved_fixture_stays_blocked_when_an_api_key_is_configured(
    fixture_directory, monkeypatch
):
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic-test-placeholder")
    case_id = "unregistered-unit-test-case"
    (fixture_directory / f"{case_id}.json").write_bytes(_CONTEXT.encode("utf-8"))
    transport = Mock()

    with pytest.raises(SyntheticEmailGateError, match="not approved"):
        GeminiExtractor(transport, model="synthetic-test").extract(case_id)

    transport.assert_not_called()


@pytest.mark.parametrize(
    "input_value",
    [
        ExtractionPrompt(EXTRACTION_SYSTEM_INSTRUCTION, _CONTEXT),
        SimpleNamespace(is_synthetic=True, subject="Fictional mailbox message"),
        {"case_id": _CASE_ID, "is_synthetic": True},
        _CONTEXT,
        None,
    ],
)
def test_raw_content_and_labels_cannot_select_a_fixture(
    fixture_directory, monkeypatch, input_value
):
    approve_context(monkeypatch)
    (fixture_directory / f"{_CASE_ID}.json").write_bytes(_CONTEXT.encode("utf-8"))
    transport = Mock()

    with pytest.raises(SyntheticEmailGateError, match="fixture ID"):
        GeminiExtractor(transport, model="synthetic-test").extract(input_value)

    transport.assert_not_called()


@pytest.mark.parametrize("case_id", ["../outside", r"..\outside", r"C:\outside", ""])
def test_path_like_fixture_ids_are_rejected(monkeypatch, case_id):
    approve_context(monkeypatch, case_id=case_id)
    transport = Mock()

    with pytest.raises(SyntheticEmailGateError, match="fixture ID"):
        GeminiExtractor(transport, model="synthetic-test").extract(case_id)

    transport.assert_not_called()


def test_resolved_fixture_cannot_escape_its_directory(fixture_directory, monkeypatch):
    approve_context(monkeypatch)
    fixture = fixture_directory / f"{_CASE_ID}.json"
    outside = fixture_directory.parent / "outside.json"
    outside.write_bytes(_CONTEXT.encode("utf-8"))
    original_resolve = Path.resolve

    def resolve(path, strict=False):
        return outside if path == fixture else original_resolve(path, strict=strict)

    monkeypatch.setattr(Path, "resolve", resolve)
    transport = Mock()

    with pytest.raises(SyntheticEmailGateError, match="location is invalid"):
        GeminiExtractor(transport, model="synthetic-test").extract(_CASE_ID)

    transport.assert_not_called()


@pytest.mark.parametrize("substitute", [None, b"\xff", b'{"body":"Modified fixture"}'])
def test_missing_unreadable_or_modified_fixture_never_reaches_transport(
    fixture_directory, monkeypatch, substitute
):
    approve_context(monkeypatch)
    fixture = fixture_directory / f"{_CASE_ID}.json"
    if substitute is not None:
        fixture.write_bytes(substitute)
    transport = Mock()

    with pytest.raises(SyntheticEmailGateError) as raised:
        GeminiExtractor(transport, model="synthetic-test").extract(_CASE_ID)

    assert "Modified fixture" not in str(raised.value)
    transport.assert_not_called()


@pytest.mark.parametrize("contents", ["Syntax error", "[]", "null"])
def test_approving_digest_does_not_allow_non_object_json(
    fixture_directory, monkeypatch, contents
):
    approve_context(monkeypatch, contents)
    (fixture_directory / f"{_CASE_ID}.json").write_bytes(contents.encode("utf-8"))
    transport = Mock()

    with pytest.raises(SyntheticEmailGateError, match="JSON"):
        GeminiExtractor(transport, model="synthetic-test").extract(_CASE_ID)

    transport.assert_not_called()


def test_retries_reuse_verified_content_and_next_extraction_rechecks_file(
    fixture_directory, monkeypatch
):
    approve_context(monkeypatch)
    fixture = fixture_directory / f"{_CASE_ID}.json"
    fixture.write_bytes(_CONTEXT.encode("utf-8"))
    requests = []

    def transport(*, contents, **kwargs):
        requests.append(contents)
        if len(requests) == 1:
            fixture.write_bytes(b'{"body":"Replacement after first call"}')
            raise errors.ServerError(503, {"error": {"message": "Synthetic failure"}})
        return empty_task_response()

    extractor = GeminiExtractor(
        transport, model="synthetic-test", pause_seconds=0, sleep=Mock()
    )

    assert extractor.extract(_CASE_ID).tasks == []
    with pytest.raises(SyntheticEmailGateError, match="differs from"):
        extractor.extract(_CASE_ID)

    assert requests == [_CONTEXT, _CONTEXT]
