"""Process eligible Outlook emails and record their outcomes."""

import json
import os
from collections.abc import Callable, Iterator
from datetime import datetime, timezone
from time import perf_counter

import httpx2
from google import genai
from google.genai import types
from sqlalchemy import case, func, select

from app.database import SessionLocal
from app.email_service import EmailService
from app.extraction_prompt import _read_recipients
from app.extraction_retry import retry_not_before, retryable_failure
from app.gemini_extractor import GeminiExtractionError, GeminiExtractor
from app.models import Email, EmailStatus, ProcessingLog, User
from app.outlook_mailbox import OutlookMailbox
from app.real_email_gate import (
    EXTRACTABLE_STATUSES, OutlookMessageUnavailable, RealEmailExtractionDisabled, RealEmailExtractionError,
    contains_application_secret, require_real_email_extraction,
)
from app.task_persistence import persist_personal_tasks
from app.task_reconciliation import reconcile_tasks
from app.task_timing import ist_now

def _pending(user_id: int):
    return (
        Email.user_id == user_id, Email.status.in_(EXTRACTABLE_STATUSES),
        Email.classification_flags.is_not(None), Email.body_clean.is_not(None),
        Email.skip_reason.is_(None),
    )


def _automatically_eligible(instant: datetime):
    return (Email.status == EmailStatus.PENDING) | retryable_failure(instant)


def extraction_counts(user_id: int, inserted_ids: tuple[int, ...] = ()) -> dict[str, int]:
    """Count local records without creating a client or reading message text."""
    with SessionLocal() as session:
        pending = select(func.count()).select_from(Email).where(*_pending(user_id))
        eligible = pending.where(_automatically_eligible(datetime.now(timezone.utc)))
        fresh = pending.where(Email.status == EmailStatus.PENDING)
        return {
            "eligible": session.scalar(eligible),
            "pending": session.scalar(fresh),
            "previously_pending": session.scalar(fresh.where(Email.id.not_in(inserted_ids))),
            "retryable": session.scalar(eligible.where(Email.status == EmailStatus.FAILED)),
            "ineligible_failures": session.scalar(pending.where(Email.status == EmailStatus.FAILED))
            - session.scalar(eligible.where(Email.status == EmailStatus.FAILED)),
        }


class RealEmailExtractionService:
    """Use a row lock to prevent concurrent attempts for the same email."""

    def __init__(
        self, extractor: GeminiExtractor, mailbox: OutlookMailbox, *,
        clock: Callable[[], datetime] | None = None,
    ):
        self.extractor = extractor
        self.mailbox = mailbox
        self.clock = clock

    def process(
        self, user_id: int, *, limit: int | None = None, include_history: bool = False,
        email_id: int | None = None, capture_details: bool = False,
        deferred_ids: frozenset[str] = frozenset(),
        ensure_active: Callable[[], None] | None = None,
    ) -> Iterator[dict]:
        require_real_email_extraction()
        mailbox_scope = Email.user.has(User.ms_email == self.mailbox.address)
        query = select(Email.id).where(*_pending(user_id), mailbox_scope)
        if deferred_ids:
            query = query.where(Email.graph_message_id.not_in(deferred_ids))
        if email_id is not None:
            query = query.where(Email.id == email_id)
        elif not include_history:
            query = query.where(_automatically_eligible(self._now()))
        # Preserve priority across unrelated conversations, but process the
        # eligible messages within one conversation from original to latest.
        conversation = Email.conversation_id.collate("utf8mb4_bin")
        per_message = case((conversation.is_(None) | (conversation == ""), Email.id))
        thread = (conversation, per_message)
        newest = func.max(Email.received_at).over(partition_by=thread)
        newest_id = func.max(Email.id).over(partition_by=thread)
        with SessionLocal() as session:
            ids = session.scalars(query.order_by(newest.desc(), newest_id.desc(), Email.received_at, Email.id)
                                  .limit(limit)).all()
        automatic = not include_history and email_id is None
        for candidate_id in ids:
            require_real_email_extraction()
            if ensure_active is not None:
                ensure_active()
            with SessionLocal.begin() as session:
                candidate = select(Email).where(
                    *_pending(user_id), mailbox_scope, Email.id == candidate_id,
                )
                if automatic:
                    candidate = candidate.where(_automatically_eligible(self._now()))
                email = session.scalar(candidate.with_for_update(skip_locked=True))
                if email is None:
                    continue
                result = self._process_locked(session, email, capture_details, ensure_active)
            # Display only after committing the terminal outcome.
            yield result
            if result["outcome"] == "temporary_failure":
                break

    def _now(self) -> datetime:
        return self.clock() if self.clock is not None else datetime.now(timezone.utc)

    def _process_locked(self, session, email: Email, capture_details: bool, ensure_active=None) -> dict:
        started = perf_counter()
        trace: dict = {}
        response = None
        error = None
        next_retry = None
        persisted_tasks = 0
        reconciled_tasks = 0
        recipient_names: dict[str, str] = {}

        def check_active():
            if ensure_active is not None:
                ensure_active()
            location = self.mailbox.locate(email.graph_message_id)
            if location.state != "active":
                raise OutlookMessageUnavailable(location.state)
            recipient_names.clear()
            recipient_names.update(location.recipients)
            return location.recipients

        try:
            response = self.extractor.extract_outlook_email(
                session, user_id=email.user_id, email_id=email.id,
                trace=trace, capture_details=capture_details,
                mailbox_address=self.mailbox.address, check_active=check_active,
            )
        except RealEmailExtractionDisabled:
            raise
        except OutlookMessageUnavailable as exc:
            if exc.state == "deleted":
                EmailService.delete_locked_email(session, email)
            # Drop captured context when Outlook no longer confirms active mail.
            return {
                "email_id": email.id, "outcome": "deleted" if exc.state == "deleted" else "outlook_deferred",
                "trace": {"attempts": trace.get("attempts", [])},
            }
        except RealEmailExtractionError as exc:
            outcome, error = "context_blocked", str(exc)
        except GeminiExtractionError as exc:
            error = str(exc)
            if exc.invalid_response:
                outcome = "invalid_response"
                if exc.category != "nonretryable_response":
                    next_retry = retry_not_before(self._now(), 0)
            elif exc.retryable or exc.status_code in {401, 403, 404}:
                # Configuration/access failures can recover on a later run. Do
                # not consume the rest of the mailbox against a blocked account.
                outcome = "temporary_failure"
                next_retry = retry_not_before(self._now(), exc.retry_delay)
            else:
                outcome = "failed"
        else:
            if ensure_active is not None:
                ensure_active()
            today = ist_now(self.clock() if self.clock is not None else None).date()
            remaining, reconciled_tasks = reconcile_tasks(session, email, response, today=today)
            persisted_tasks = persist_personal_tasks(
                session, email, remaining, mailbox_address=self.mailbox.address,
                recipient_names=recipient_names, today=today,
            )
            outcome = "tasks_found" if response.tasks else "no_tasks"

        email.status = EmailStatus.PROCESSED if response is not None else EmailStatus.FAILED
        usage = trace.get("usage", {})
        session.add(ProcessingLog(
            email_id=email.id, model=self.extractor.model, status=outcome, error=error,
            input_tokens=usage.get("input"), output_tokens=usage.get("output"),
            retry_not_before=next_retry,
        ))
        source = {
            "subject": email.subject, "sender": {"name": email.sender_name, "email": email.sender_email},
            "received_at_utc": email.received_at.replace(tzinfo=timezone.utc).isoformat(),
            "outlook_link": email.web_link,
        }
        if capture_details:
            source.update(to=_read_recipients(email.to_emails), cc=_read_recipients(email.cc_emails),
                          raw_body=email.body_raw, cleaned_body=email.body_clean,
                          raw_content_type=email.body_content_type,
                          classification_flags=email.classification_flags, status="eligible",
                          has_attachments=email.has_attachments, skip_reason=email.skip_reason)
        final = response.model_dump(mode="json") if response is not None else None
        parsed = trace.get("parsed")
        changes = []
        if parsed is not None and final is not None:
            for number, (before, after) in enumerate(zip(parsed["tasks"], final["tasks"], strict=True), 1):
                for field, value in before.items():
                    if value != after[field]:
                        changes.append({"task": number, "field": field, "before": value, "after": after[field]})
        return {
            "email_id": email.id, "model": self.extractor.model, "outcome": outcome,
            "error": error, "source": source, "final": final, "trace": trace,
            "validation_changes": changes, "seconds": perf_counter() - started,
            "persisted_tasks": persisted_tasks,
            "reconciled_tasks": reconciled_tasks,
        }


def run_real_email_extraction(user_id: int, *, mailbox: OutlookMailbox, **options) -> Iterator[dict]:
    """Execute the persisted Outlook path using the Gemini Developer API."""
    require_real_email_extraction()
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key:
        raise RealEmailExtractionError("GEMINI_API_KEY is not configured.")
    status = None

    def observe(response):
        nonlocal status
        status = response.status_code

    with httpx2.Client(event_hooks={"response": [observe]}) as http:
        with genai.Client(
            api_key=key, vertexai=False,
            http_options=types.HttpOptions(
                base_url="https://generativelanguage.googleapis.com", httpx_client=http,
            ),
        ) as client:
            extractor = GeminiExtractor(client.models.generate_content, http_status=lambda: status)
            yield from RealEmailExtractionService(extractor, mailbox).process(user_id, **options)


def _safe_display(value) -> str:
    rendered = value if isinstance(value, str) else json.dumps(value, ensure_ascii=True, indent=2)
    if contains_application_secret(value) or contains_application_secret(rendered):
        return "[withheld: possible application credential]"
    return rendered


def display_extraction(result: dict, *, details: bool = False) -> None:
    """Display results on request without writing message text to application logs."""
    if result["outcome"] in {"deleted", "outlook_deferred"}:
        print(f"Email {result['email_id']} | {result['outcome']}")
        return
    source = result["source"]
    print(f"Email {result['email_id']} | {result['outcome']} | {_safe_display(source['subject'])}")
    if result["error"]:
        print(f"  {_safe_display(result['error'])}")
    if result["final"] is not None:
        tasks = result["final"]["tasks"]
        if not tasks:
            print("  No actionable tasks.")
        for task in tasks:
            print(f"  {_safe_display(task['title'])}")
            print(f"    Owner: {_safe_display(task['owner'])} | Due: {_safe_display(task['due_date'])}"
                  f" | Priority: {task['priority']} | Review: {task['requires_review']}")
            print(f"    Evidence: {_safe_display(task['evidence'])}")
            print(f"    Sender: {_safe_display(source['sender'])} | Received: {source['received_at_utc']}")
            if source["outlook_link"]:
                print(f"    Outlook: {_safe_display(source['outlook_link'])}")
    if details:
        print(_safe_display(result))
