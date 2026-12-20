"""Verify Gemini extraction with synthetic content and mocked transport."""

import json
from datetime import date, datetime
from hashlib import sha256
from types import SimpleNamespace
from unittest.mock import Mock

import httpx2
import pytest
from google import genai
from google.genai import errors, types

from app import synthetic_email_gate
from app.extraction_prompt import build_extraction_prompt
from app.extraction_schemas import TaskExtractionResult
from app.gemini_extractor import GeminiExtractionError, GeminiExtractor
from app.synthetic_email_gate import SyntheticEmailGateError


_MODEL = "gemini-synthetic-test"


class FakeClock:
    def __init__(self):
        self.now = 0.0
        self.sleeps = []

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


@pytest.fixture
def prompt():
    email = SimpleNamespace(
        subject="Synthetic handoff",
        sender_name="Test Sender",
        sender_email="sender@example.invalid",
        to_emails='["alex@example.invalid"]',
        cc_emails="[]",
        received_at=datetime(2026, 12, 11, 10),
        body_clean="Alex, send the checklist by 14 December 2026.",
        classification_flags=["short_body"],
    )
    return build_extraction_prompt(email, timezone_name="Asia/Kolkata")


@pytest.fixture
def approved_case(prompt, tmp_path, monkeypatch):
    case_id = "synthetic-handoff"
    contents = prompt.email_context.encode("utf-8")
    (tmp_path / f"{case_id}.json").write_bytes(contents)
    monkeypatch.setattr(synthetic_email_gate, "_FIXTURE_DIRECTORY", tmp_path)
    monkeypatch.setattr(
        synthetic_email_gate, "_APPROVED_FIXTURES", {case_id: sha256(contents).hexdigest()}
    )
    return case_id


@pytest.fixture
def task_json():
    return {
        "tasks": [
            {
                "title": "Send the checklist",
                "owner": "Alex",
                "due_date": "2026-12-14",
                "priority": "normal",
                "requires_review": False,
                "evidence": {
                    "task": "send the checklist",
                    "owner": "Alex",
                    "deadline": "by 14 December 2026",
                    "priority": None,
                },
            },
        ],
    }


def response(text='{"tasks": []}', finish_reason=types.FinishReason.STOP):
    return types.GenerateContentResponse(
        candidates=[
            types.Candidate(
                content=types.Content(parts=[types.Part(text=text)], role="model"),
                finish_reason=finish_reason,
            )
        ],
    )


def api_error(status_code, retry_after=None):
    headers = {"Retry-After": retry_after} if retry_after is not None else {}
    error_class = errors.ServerError if status_code >= 500 else errors.ClientError
    return error_class(
        status_code,
        {"error": {"message": "Synthetic provider details must remain private"}},
        httpx2.Response(status_code, headers=headers),
    )


def make_extractor(transport, clock, *, pause_seconds=7):
    return GeminiExtractor(
        transport,
        model=_MODEL,
        pause_seconds=pause_seconds,
        sleep=clock.sleep,
        monotonic=clock.monotonic,
    )


def test_sdk_sends_schema_with_separate_email_context_through_mock_transport(
    approved_case, prompt, task_json
):
    clock = FakeClock()
    requests = []

    def handle(request):
        requests.append(json.loads(request.content))
        if len(requests) == 1:
            return httpx2.Response(
                429,
                headers={"Retry-After": "12"},
                json={"error": {"code": 429, "message": "Synthetic rate limit"}},
            )
        return httpx2.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [{"text": json.dumps(task_json)}],
                            "role": "model",
                        },
                        "finishReason": "STOP",
                    },
                ],
            },
        )

    with httpx2.Client(transport=httpx2.MockTransport(handle)) as http_client:
        with genai.Client(
            api_key="synthetic-test-key",
            vertexai=False,
            http_options=types.HttpOptions(httpx_client=http_client),
        ) as client:
            result = make_extractor(client.models.generate_content, clock).extract(
                approved_case
            )

    assert result.tasks[0].due_date == date(2026, 12, 14)
    assert result.tasks[0].evidence.owner == "Alex"
    assert clock.sleeps == [12]
    assert len(requests) == 2
    assert requests[0] == requests[1]
    sent = requests[0]
    assert sent["contents"][0]["parts"][0]["text"] == prompt.email_context
    assert sent["systemInstruction"]["parts"][0]["text"] == prompt.system_instruction
    assert "JSON Schema" not in sent["systemInstruction"]["parts"][0]["text"]
    config = sent["generationConfig"]
    assert config["responseMimeType"] == "application/json"
    assert config["responseJsonSchema"] == TaskExtractionResult.model_json_schema()
    assert "tools" not in sent


def test_environment_controls_model_and_pacing_across_extractions(
    approved_case, monkeypatch
):
    monkeypatch.setenv("GEMINI_MODEL", _MODEL)
    monkeypatch.setenv("LLM_CALL_PAUSE_SECONDS", "2.5")
    call = Mock(return_value=response())
    clock = FakeClock()
    extractor = GeminiExtractor(call, sleep=clock.sleep, monotonic=clock.monotonic)

    assert extractor.extract(approved_case).tasks == []
    assert clock.sleeps == []
    clock.now += 1.0
    assert extractor.extract(approved_case).tasks == []

    assert clock.sleeps == [1.5]
    assert call.call_args.kwargs["model"] == _MODEL
    config = call.call_args.kwargs["config"]
    assert config.automatic_function_calling.disable is True
    assert config.http_options.timeout == 30_000
    assert config.http_options.retry_options.attempts == 1


@pytest.mark.parametrize(
    "failure",
    [
        api_error(503),
        api_error(504),
        api_error(429, "invalid"),
        httpx2.ReadTimeout("Synthetic timeout"),
    ],
)
def test_transient_failures_count_toward_pacing(approved_case, failure):
    call = Mock(side_effect=[failure, response()])
    clock = FakeClock()

    assert make_extractor(call, clock).extract(approved_case).tasks == []

    assert call.call_count == 2
    assert clock.sleeps == [7]


@pytest.mark.parametrize(("failure", "category", "status"), [
    (api_error(503), "provider_unavailable", 503),
    (api_error(429), "rate_limit", 429),
    (httpx2.ReadTimeout("private provider details"), "timeout", None),
    (httpx2.ConnectError("private provider details"), "transport_error", None),
])
def test_retries_are_bounded_and_use_exponential_backoff(approved_case, failure, category, status):
    call = Mock(side_effect=failure)
    clock = FakeClock()

    with pytest.raises(GeminiExtractionError, match="after 3 attempts") as raised:
        make_extractor(call, clock, pause_seconds=0).extract(approved_case)

    assert raised.value.retryable is True
    assert raised.value.status_code == status
    assert category in str(raised.value)
    assert "private provider details" not in str(raised.value)
    if status:
        assert f"HTTP {status}" in str(raised.value)
    assert call.call_count == 3
    assert clock.sleeps == [2, 4]


def test_long_retry_after_defers_calls_without_sleeping_early(approved_case):
    call = Mock(side_effect=[api_error(429, "120"), response()])
    clock = FakeClock()
    extractor = make_extractor(call, clock)

    with pytest.raises(GeminiExtractionError, match="provider cooldown") as raised:
        extractor.extract(approved_case)
    assert raised.value.status_code == 429
    assert raised.value.retryable is True
    with pytest.raises(GeminiExtractionError, match="provider cooldown"):
        extractor.extract(approved_case)
    assert call.call_count == 1
    assert clock.sleeps == []

    clock.now = 120
    assert extractor.extract(approved_case).tasks == []
    assert call.call_count == 2


@pytest.mark.parametrize("status", [400, 401, 403, 404])
def test_permanent_api_errors_are_sanitized_and_not_retried(approved_case, status):
    call = Mock(side_effect=api_error(status))
    clock = FakeClock()

    with pytest.raises(GeminiExtractionError, match=f"HTTP {status}") as raised:
        make_extractor(call, clock).extract(approved_case)

    assert raised.value.status_code == status
    assert raised.value.retryable is False
    assert "Synthetic provider details" not in str(raised.value)
    assert raised.value.__suppress_context__ is True
    assert call.call_count == 1
    assert clock.sleeps == []


@pytest.mark.parametrize(
    "payload",
    [
        types.GenerateContentResponse(),
        response(finish_reason=types.FinishReason.MAX_TOKENS),
        response(finish_reason=types.FinishReason.SAFETY),
        response(""),
        response("Synthetic text outside JSON"),
        response('{"tasks": null}'),
    ],
)
def test_invalid_or_incomplete_model_responses_are_not_retried(approved_case, payload):
    call = Mock(return_value=payload)
    clock = FakeClock()

    with pytest.raises(GeminiExtractionError) as raised:
        make_extractor(call, clock).extract(approved_case)

    assert raised.value.retryable is False
    assert "Synthetic text outside JSON" not in str(raised.value)
    assert call.call_count == 1
    assert clock.sleeps == []


def test_pydantic_evidence_requirements_apply_to_model_output(approved_case, task_json):
    task_json["tasks"][0]["evidence"]["owner"] = None
    call = Mock(return_value=response(json.dumps(task_json)))

    with pytest.raises(GeminiExtractionError, match="invalid task extraction JSON"):
        make_extractor(call, FakeClock()).extract(approved_case)

    call.assert_called_once()


def test_schema_diagnostics_exclude_unknown_keys_and_values(approved_case, task_json):
    task_json["tasks"][0]["requires_review"] = "private value"
    task_json["tasks"][0]["private key"] = "private value"
    call = Mock(return_value=response(json.dumps(task_json)))

    with pytest.raises(GeminiExtractionError) as raised:
        make_extractor(call, FakeClock()).extract(approved_case)

    diagnostic = str(raised.value)
    assert "tasks.0.requires_review: bool_type" in diagnostic
    assert "tasks.0.<unknown>: extra_forbidden" in diagnostic
    assert "private" not in diagnostic


@pytest.mark.parametrize("pause", ["invalid", "-1", "nan", "inf"])
def test_invalid_pacing_configuration_fails_before_any_call(monkeypatch, pause):
    monkeypatch.setenv("LLM_CALL_PAUSE_SECONDS", pause)
    call = Mock()

    with pytest.raises(ValueError, match="LLM_CALL_PAUSE_SECONDS"):
        GeminiExtractor(call, model=_MODEL)

    call.assert_not_called()


@pytest.mark.parametrize("valid", [True, False])
def test_usage_is_logged_once_even_if_response_validation_fails(approved_case, caplog, valid):
    caplog.set_level("INFO", logger="app.gemini_extractor")
    reply = response('{"tasks": []}' if valid else "private synthetic output")
    reply.usage_metadata = types.GenerateContentResponseUsageMetadata(
        prompt_token_count=20, cached_content_token_count=3,
        candidates_token_count=4, thoughts_token_count=2,
        tool_use_prompt_token_count=0, total_token_count=26,
    )
    call = Mock(side_effect=[api_error(503), reply])
    extractor = make_extractor(call, FakeClock())

    if valid:
        assert extractor.extract(approved_case).tasks == []
    else:
        with pytest.raises(GeminiExtractionError):
            extractor.extract(approved_case)

    failure, usage, summary = map(json.loads, caplog.messages)
    assert len({entry["run_id"] for entry in (failure, usage, summary)}) == 1
    assert failure["status"] == "http_error" and failure["http_status"] == 503
    assert failure["attempt"] == 1 and usage["attempt"] == 2
    assert usage["event"] == "gemini_request" and usage["status"] == "response_received"
    assert [usage[key] for key in (
        "input_tokens", "cached_input_tokens", "candidate_tokens",
        "thought_tokens", "tool_input_tokens", "total_tokens",
    )] == [20, 3, 4, 2, 0, 26]
    assert summary["event"] == "gemini_extraction"
    assert summary["status"] == ("succeeded" if valid else "response_invalid")
    assert summary["case_id"] == approved_case and summary["model"] == _MODEL
    assert "private synthetic output" not in caplog.text
    assert "Synthetic provider details" not in caplog.text
    assert "sender@example.invalid" not in caplog.text


def test_absent_usage_is_unknown_and_permanent_errors_are_logged(approved_case, caplog):
    caplog.set_level("INFO", logger="app.gemini_extractor")
    call = Mock(side_effect=[response(), api_error(403)])
    extractor = make_extractor(call, FakeClock())

    extractor.extract(approved_case)
    with pytest.raises(GeminiExtractionError, match="HTTP 403"):
        extractor.extract(approved_case)

    usage, success, failure, summary = map(json.loads, caplog.messages)
    assert usage["input_tokens"] is usage["candidate_tokens"] is usage["total_tokens"] is None
    assert success["run_id"] != summary["run_id"]
    assert failure["run_id"] == summary["run_id"]
    assert summary["status"] == "request_failed"


def test_rejected_input_is_not_logged_or_sent(caplog):
    caplog.set_level("INFO", logger="app.gemini_extractor")
    call = Mock()
    with pytest.raises(SyntheticEmailGateError):
        make_extractor(call, FakeClock()).extract("unapproved-private-value")

    (event,) = map(json.loads, caplog.messages)
    assert event["status"] == "fixture_rejected"
    assert set(event) == {"event", "run_id", "status"}
    assert "unapproved-private-value" not in caplog.text
    call.assert_not_called()
