"""Validate Gemini task extraction responses and pace generation requests."""

import math
import os
import time
from collections.abc import Callable
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from threading import Lock
from typing import Protocol

import httpx
import httpx2
from google.genai import errors, types
from pydantic import ValidationError

from app.extraction_prompt import EXTRACTION_SYSTEM_INSTRUCTION
from app.extraction_schemas import TaskExtractionResult
from app.synthetic_email_gate import load_approved_email_context


_DEFAULT_MODEL = "gemini-3.5-flash-lite"
_DEFAULT_PAUSE_SECONDS = "7"
_MAX_ATTEMPTS = 3
_MAX_RETRY_WAIT_SECONDS = 60
_REQUEST_TIMEOUT_MS = 30_000
_RETRYABLE_STATUSES = frozenset({408, 429, 500, 502, 503, 504})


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
    ) -> None:
        super().__init__(message)
        self.retryable = retryable
        self.status_code = status_code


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
    """Extract only approved synthetic email fixtures through a supplied transport."""

    def __init__(
        self,
        generate_content: _GenerateContent,
        *,
        model: str | None = None,
        pause_seconds: float | None = None,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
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
        self._next_call_at = float("-inf")
        self._retry_at = float("-inf")
        self._request_lock = Lock()

    def extract(self, case_id: str) -> TaskExtractionResult:
        """Check fixture approval before requesting a structured response."""
        email_context = load_approved_email_context(case_id)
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
            response = self._request(email_context, config)

        if (
            not response.candidates
            or response.candidates[0].finish_reason != types.FinishReason.STOP
        ):
            raise GeminiExtractionError("Gemini did not return a complete candidate.")
        text = response.text
        if not text:
            raise GeminiExtractionError("Gemini returned no JSON content.")
        try:
            return TaskExtractionResult.model_validate_json(text)
        except ValidationError:
            raise GeminiExtractionError(
                "Gemini returned invalid task extraction JSON."
            ) from None

    def _request(
        self, contents: str, config: types.GenerateContentConfig
    ) -> types.GenerateContentResponse:
        status_code = None
        for attempt in range(1, _MAX_ATTEMPTS + 1):
            now = self._monotonic()
            cooldown = self._retry_at - now
            if cooldown > _MAX_RETRY_WAIT_SECONDS:
                raise GeminiExtractionError(
                    "Gemini retry is deferred by the provider cooldown.", retryable=True
                )
            wait = max(self._next_call_at - now, cooldown)
            if wait > 0:
                self._sleep(wait)
            self._next_call_at = self._monotonic() + self._pause_seconds

            try:
                return self._generate_content(
                    model=self.model, contents=contents, config=config
                )
            except errors.APIError as error:
                status_code = error.code
                if status_code not in _RETRYABLE_STATUSES:
                    raise GeminiExtractionError(
                        f"Gemini request failed with HTTP {status_code}.",
                        status_code=status_code,
                    ) from None
                retry_after = _retry_after_seconds(error)
            except (httpx.TransportError, httpx2.TransportError):
                status_code = None
                retry_after = 0.0

            self._retry_at = self._monotonic() + max(2 ** attempt, retry_after)
            if retry_after > _MAX_RETRY_WAIT_SECONDS:
                raise GeminiExtractionError(
                    "Gemini retry is deferred by the provider cooldown.",
                    retryable=True,
                    status_code=status_code,
                )
        raise GeminiExtractionError(
            f"Gemini request failed after {_MAX_ATTEMPTS} attempts.",
            retryable=True,
            status_code=status_code,
        )
