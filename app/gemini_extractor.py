"""Validate Gemini task extraction responses and pace generation requests."""

import json
import logging
import math
import os
import time
from collections.abc import Callable
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from threading import Lock
from typing import TYPE_CHECKING, Protocol
from uuid import uuid4

import httpx
import httpx2
from google.genai import errors, types
from pydantic import ValidationError

from app.extraction_prompt import EXTRACTION_SYSTEM_INSTRUCTION
from app.extraction_schemas import ExtractedTask, TaskEvidence, TaskExtractionResult
from app.extraction_validation import validate_extraction
from app.synthetic_email_gate import SyntheticEmailGateError, load_approved_email_context

if TYPE_CHECKING:
    from sqlalchemy.orm import Session


_DEFAULT_MODEL = "gemini-3.5-flash-lite"
_DEFAULT_PAUSE_SECONDS = "7"
_MAX_ATTEMPTS = 3
_MAX_RETRY_WAIT_SECONDS = 60
_REQUEST_TIMEOUT_MS = 30_000
_RETRYABLE_STATUSES = frozenset({408, 429, 500, 502, 503, 504})
_LOGGER = logging.getLogger(__name__)
_RESPONSE_FIELDS = TaskExtractionResult.model_fields.keys() | ExtractedTask.model_fields.keys() | TaskEvidence.model_fields.keys()


def _http_failure(status: int | None) -> str:
    if status == 408:
        return "timeout"
    if status == 429:
        return "rate_limit"
    if status in {401, 403}:
        return "authentication_or_permission"
    if status is not None and 500 <= status < 600:
        return "provider_unavailable"
    return "http_error"


def _schema_issues(issues: list) -> str:
    summaries = []
    for issue in issues[:8]:
        location = issue["loc"]
        segments = [
            str(part) if type(part) is int or (
                part in _RESPONSE_FIELDS and not (issue["type"] == "extra_forbidden" and index == len(location) - 1)
            ) else "<unknown>"
            for index, part in enumerate(location)
        ]
        summaries.append(f"{'.'.join(segments) or '<root>'}: {issue['type']}")
    return "; ".join(summaries)


def _log_event(event: str, run_id: str, status: str, **fields: object) -> None:
    _LOGGER.info(
        "%s", json.dumps({"event": event, "run_id": run_id, "status": status, **fields})
    )


class _GenerateContent(Protocol):
    def __call__(
        self, *, model: str, contents: str, config: types.GenerateContentConfig
    ) -> types.GenerateContentResponse: ...


class GeminiExtractionError(RuntimeError):
    """An extraction failure with no email text or raw provider details."""

    def __init__(
        self,
        message: str,
        *,
        retryable: bool = False,
        status_code: int | None = None,
        invalid_response: bool = False,
        retry_delay: float = 0.0,
        category: str | None = None,
    ) -> None:
        if category:
            status = f", HTTP {status_code}" if status_code is not None else ""
            message = f"{message} [{category}{status}]"
        super().__init__(message)
        self.category = category
        self.retryable = retryable
        self.status_code = status_code
        self.invalid_response = invalid_response
        self.retry_delay = retry_delay


def _retry_after_seconds(error: errors.APIError) -> float:
    """Read the provider's Retry-After timing hint when available."""
    if error.response is None:
        return 0.0
    value = error.response.headers.get("Retry-After")
    if not value:
        return 0.0

    try:
        return float(max(0, int(value)))
    except OverflowError:
        return math.inf
    except ValueError:
        try:
            retry_at = parsedate_to_datetime(value)
            if retry_at.tzinfo is None:
                retry_at = retry_at.replace(tzinfo=timezone.utc)
            return max(0.0, (retry_at - datetime.now(timezone.utc)).total_seconds())
        except (ValueError, TypeError, OverflowError):
            return 0.0


class GeminiExtractor:
    """Extract approved fixtures or eligible persisted Outlook messages."""

    def __init__(
        self,
        generate_content: _GenerateContent,
        *,
        model: str | None = None,
        pause_seconds: float | None = None,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
        http_status: Callable[[], int | None] | None = None,
    ) -> None:
        configured_model = (
            os.getenv("GEMINI_MODEL", _DEFAULT_MODEL) if model is None else model
        )
        self.model = configured_model.strip()
        if not self.model:
            raise ValueError("GEMINI_MODEL must name a model.")

        configured_pause = (
            os.getenv("LLM_CALL_PAUSE_SECONDS", _DEFAULT_PAUSE_SECONDS)
            if pause_seconds is None
            else pause_seconds
        )
        invalid_pause = "LLM_CALL_PAUSE_SECONDS must be finite and non-negative."
        try:
            self._pause_seconds = float(configured_pause)
        except (ValueError, OverflowError):
            raise ValueError(invalid_pause) from None
        if not math.isfinite(self._pause_seconds) or self._pause_seconds < 0:
            raise ValueError(invalid_pause)

        self._generate_content = generate_content
        self._sleep = sleep
        self._monotonic = monotonic
        self._http_status = http_status
        self._next_call_at = float("-inf")
        self._retry_at = float("-inf")
        self._request_lock = Lock()

    def extract(self, case_id: str) -> TaskExtractionResult:
        """Check fixture approval before requesting a structured response."""
        run_id = uuid4().hex
        try:
            email_context = load_approved_email_context(case_id)
        except SyntheticEmailGateError:
            _log_event("gemini_extraction", run_id, "fixture_rejected")
            raise

        return self._extract_context(email_context, run_id, case_id=case_id)

    def extract_outlook_email(
        self, session: "Session", *, user_id: int, email_id: int, trace: dict,
        mailbox_address: str, check_active: Callable[[], tuple[tuple[str, str], ...]],
        capture_details: bool = False,
    ) -> TaskExtractionResult:
        """Extract under the caller's mailbox-scoped database transaction."""
        from app.real_email_gate import load_real_email_context, require_real_email_extraction
        from app.models import User

        context = load_real_email_context(session, user_id, email_id, mailbox_address=mailbox_address)
        mailbox_identity = (mailbox_address, session.get(User, user_id).display_name)
        recipient_names: dict[str, str] = {}

        def before_request():
            require_real_email_extraction()
            recipient_names.clear()
            recipient_names.update(check_active())
            require_real_email_extraction()

        if capture_details:
            trace["context"] = context
        return self._extract_context(
            context, uuid4().hex, email_id=email_id,
            before_request=before_request, trace=trace,
            capture_details=capture_details, recipient_names=recipient_names,
            mailbox_identity=mailbox_identity,
        )

    def _extract_context(
        self, email_context: str, run_id: str, *,
        before_request: Callable[[], None] | None = None,
        trace: dict | None = None, capture_details: bool = False,
        recipient_names: dict[str, str] | None = None,
        mailbox_identity: tuple[str, str | None] | None = None,
        **identity: object,
    ) -> TaskExtractionResult:
        status = "request_failed"
        try:
            response = self._generate(email_context, run_id, before_request, trace)
            status = "response_invalid"
            if capture_details and trace is not None:
                trace["raw"] = response.text
            parsed = self._validate_response(response)
            if capture_details and trace is not None:
                trace["parsed"] = parsed.model_dump(mode="json")
            result = validate_extraction(
                parsed, email_context, recipient_names=recipient_names, mailbox_identity=mailbox_identity,
            )
            status = "succeeded"
            return result
        finally:
            _log_event(
                "gemini_extraction", run_id, status, model=self.model, **identity
            )

    def _generate(
        self, email_context: str, run_id: str,
        before_request: Callable[[], None] | None, trace: dict | None,
    ) -> types.GenerateContentResponse:
        config = types.GenerateContentConfig(
            system_instruction=EXTRACTION_SYSTEM_INSTRUCTION,
            response_mime_type="application/json",
            response_json_schema=TaskExtractionResult.model_json_schema(),
            automatic_function_calling=types.AutomaticFunctionCallingConfig(
                disable=True
            ),
            http_options=types.HttpOptions(
                timeout=_REQUEST_TIMEOUT_MS,
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )
        with self._request_lock:
            return self._request(email_context, config, run_id, before_request, trace)

    @staticmethod
    def _validate_response(response: types.GenerateContentResponse) -> TaskExtractionResult:
        if (
            not response.candidates
            or response.candidates[0].finish_reason != types.FinishReason.STOP
        ):
            rejection = getattr(getattr(response, "prompt_feedback", None), "block_reason", None)
            finish = response.candidates[0].finish_reason if response.candidates else None
            terminal = bool(rejection) or finish not in (None, types.FinishReason.MAX_TOKENS)
            raise GeminiExtractionError(
                "Gemini did not return a complete candidate.", invalid_response=True,
                category="nonretryable_response" if terminal else None,
            )
        text = response.text
        if not text:
            raise GeminiExtractionError("Gemini returned no JSON content.", invalid_response=True)
        try:
            return TaskExtractionResult.model_validate_json(text)
        except ValidationError as error:
            issues = error.errors(include_url=False, include_context=False, include_input=False)
            kind = "malformed JSON" if any(issue["type"] == "json_invalid" for issue in issues) else "schema validation failed"
            raise GeminiExtractionError(
                f"Gemini returned invalid task extraction JSON ({kind}). {_schema_issues(issues)}",
                invalid_response=True,
            ) from None

    def _request(
        self, contents: str, config: types.GenerateContentConfig, run_id: str,
        before_request: Callable[[], None] | None, trace: dict | None,
    ) -> types.GenerateContentResponse:
        status_code = None
        category = "cooldown"
        for attempt in range(1, _MAX_ATTEMPTS + 1):
            now = self._monotonic()
            cooldown = self._retry_at - now
            if cooldown > _MAX_RETRY_WAIT_SECONDS:
                raise GeminiExtractionError(
                    "Gemini retry is deferred by the provider cooldown.", retryable=True,
                    retry_delay=cooldown, category="cooldown",
                )
            wait = max(self._next_call_at - now, cooldown)
            if wait > 0:
                self._sleep(wait)
            if before_request is not None:
                before_request()
            self._next_call_at = self._monotonic() + self._pause_seconds

            started = self._monotonic()
            attempt_info: dict = {"attempt": attempt}
            if trace is not None:
                trace.setdefault("attempts", []).append(attempt_info)
            try:
                response = self._generate_content(
                    model=self.model, contents=contents, config=config
                )
            except errors.APIError as error:
                status_code = error.code if type(error.code) is int else None
                category = _http_failure(status_code)
                attempt_info.update(outcome="http_error", http_status=status_code)
                _log_event(
                    "gemini_request", run_id, "http_error",
                    attempt=attempt, http_status=status_code,
                )
                if status_code not in _RETRYABLE_STATUSES:
                    raise GeminiExtractionError(
                        "Gemini request failed.", status_code=status_code, category=category,
                    ) from None
                retry_after = _retry_after_seconds(error)
            except (httpx.TransportError, httpx2.TransportError) as error:
                category = "timeout" if isinstance(error, (httpx.TimeoutException, httpx2.TimeoutException)) else "transport_error"
                attempt_info["outcome"] = category
                _log_event("gemini_request", run_id, category, attempt=attempt)
                status_code = None
                retry_after = 0.0
            except ValueError:
                attempt_info["outcome"] = "invalid_response"
                raise GeminiExtractionError(
                    "Gemini returned an invalid response envelope.", invalid_response=True,
                ) from None
            else:
                usage = response.usage_metadata or types.GenerateContentResponseUsageMetadata()
                attempt_info["outcome"] = "response_received"
                if self._http_status is not None:
                    attempt_info["http_status"] = self._http_status()
                if trace is not None:
                    trace["reported_model"] = response.model_version
                    trace["usage"] = {
                        "input": usage.prompt_token_count, "output": usage.candidates_token_count,
                        "thinking": usage.thoughts_token_count, "total": usage.total_token_count,
                    }
                _log_event(
                    "gemini_request",
                    run_id,
                    "response_received",
                    attempt=attempt,
                    input_tokens=usage.prompt_token_count,
                    cached_input_tokens=usage.cached_content_token_count,
                    candidate_tokens=usage.candidates_token_count,
                    thought_tokens=usage.thoughts_token_count,
                    tool_input_tokens=usage.tool_use_prompt_token_count,
                    total_tokens=usage.total_token_count,
                )
                return response
            finally:
                attempt_info["seconds"] = self._monotonic() - started

            self._retry_at = self._monotonic() + max(2 ** attempt, retry_after)
            if retry_after > _MAX_RETRY_WAIT_SECONDS:
                raise GeminiExtractionError(
                    "Gemini retry is deferred by the provider cooldown.",
                    retryable=True,
                    status_code=status_code,
                    retry_delay=retry_after,
                    category=category,
                )
        raise GeminiExtractionError(
            f"Gemini request failed after {_MAX_ATTEMPTS} attempts.",
            retryable=True,
            status_code=status_code,
            category=category,
        )
