"""Coordinate nonblocking Outlook sync requests in the local backend."""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timezone
import logging
import httpx
from threading import Event, Lock
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict
from sqlalchemy.exc import SQLAlchemyError

from app.auth import MicrosoftAuth, OutlookReauthenticationRequired
from app.database import SessionLocal, engine
from app.database_lease import LeaseLost, database_lease
from app.extraction_retry import provider_on_cooldown
from app.graph_client import MicrosoftGraphClient
from app.preprocessing_service import PreprocessingService
from app.real_email_gate import real_email_extraction_enabled
from app.real_email_service import run_real_email_extraction
from app.reminder_service import reconcile_reminders
from app.sync_service import SyncService


_LOGGER = logging.getLogger(__name__)
JobOutcome = Literal["succeeded", "partial", "failed", "busy", "reauth_required"]
SyncStage = Literal["outlook", "preprocessing", "extraction", "persistence", "reminders", "coordination"]
MAILBOX_LEASE = "mailbox-work"


class SyncBusy(RuntimeError):
    """A job for a different account already owns the local worker."""


class SyncJobState(BaseModel):
    model_config = ConfigDict(frozen=True)

    state: Literal["idle", "running", "succeeded", "partial", "failed", "busy", "reauth_required"] = "idle"
    job_id: str | None = None
    failed_stage: SyncStage | None = None


def sync_mailbox(address: str, stop: Event, *, report=None) -> JobOutcome:
    if stop.is_set():
        return "failed"
    with database_lease(engine, MAILBOX_LEASE) as lease:
        if not lease:
            return "busy"

        def ensure_active():
            if stop.is_set():
                raise LeaseLost("Mailbox synchronization is stopping.")
            lease.require()

        if report is None:
            return _sync_mailbox(address, stop, ensure_active)
        return _sync_mailbox(address, stop, ensure_active, report=report)


def _sync_mailbox(address: str, stop: Event, ensure_active, *, report=lambda stage, failed=False: None) -> JobOutcome:
    ensure_active()
    report("outlook")
    auth = MicrosoftAuth(timeout=15, allow_interactive=False, expected_address=address)
    service = SyncService(MicrosoftGraphClient(auth))
    result = service.sync_inbox(expected_address=address, ensure_active=ensure_active)
    if stop.is_set():
        return "partial"
    user_id = result["user_id"]
    if result["deferred_ids"] or not result["checkpoint_saved"]:
        report("outlook", True)
    report("preprocessing")
    preprocessing = PreprocessingService.preprocess_user(user_id)
    if preprocessing["failed_count"]:
        report("preprocessing", True)
    partial = bool(preprocessing["failed_count"] or result["deferred_ids"] or not result["checkpoint_saved"])
    if real_email_extraction_enabled() and not stop.is_set():
        report("extraction")
        with SessionLocal() as session:
            cooling_down = provider_on_cooldown(session, user_id, datetime.now(timezone.utc))
        if cooling_down:
            partial = True
            report("extraction", True)
        else:
            results = run_real_email_extraction(
                user_id, mailbox=service.mailbox, deferred_ids=result["deferred_ids"], ensure_active=ensure_active,
            )
            with closing(results):
                for record in results:
                    if record["outcome"] not in ("tasks_found", "no_tasks", "deleted"):
                        partial = True
                        report("outlook" if record["outcome"] == "outlook_deferred" else "extraction", True)
                    if stop.is_set():
                        return "partial"
    if not stop.is_set():
        ensure_active()
        report("reminders")
        with SessionLocal.begin() as session:
            reconcile_reminders(session, user_id, datetime.now(timezone.utc))
    return "partial" if partial or stop.is_set() else "succeeded"


class SyncCoordinator:
    def __init__(self, run: Callable[[str, Event], JobOutcome] | None = None):
        self._run = run
        self._state = SyncJobState()
        self._address: str | None = None
        self._lock = Lock()
        self._stop = Event()
        self._worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="emailops-sync")

    def snapshot(self, address: str) -> SyncJobState:
        with self._lock:
            return self._state if self._address == address.casefold() else SyncJobState()

    def clear_reauthentication(self, address: str) -> None:
        with self._lock:
            if self._address == address.casefold() and self._state.state == "reauth_required":
                self._state = SyncJobState()

    def start(self, address: str) -> SyncJobState:
        address = address.casefold()
        with self._lock:
            if self._stop.is_set():
                raise SyncBusy("Synchronization is shutting down.")
            if self._address == address and self._state.state == "reauth_required":
                raise SyncBusy("Reconnect Outlook before synchronizing.")
            if self._state.state == "running":
                if address != self._address:
                    raise SyncBusy("A synchronization is already running.")
                return self._state
            self._address = address
            self._state = SyncJobState(state="running", job_id=uuid4().hex)
            self._worker.submit(self._execute, address, self._state.job_id)
            return self._state

    def _execute(self, address: str, job_id: str) -> None:
        stage: SyncStage = "coordination"
        failed_stage: SyncStage | None = None

        def report(current: SyncStage, failed: bool = False) -> None:
            nonlocal stage, failed_stage
            if failed:
                failed_stage = current
            else:
                stage = current

        try:
            status = (self._run(address, self._stop) if self._run else
                      sync_mailbox(address, self._stop, report=report))
        except OutlookReauthenticationRequired:
            status = "reauth_required"
        except httpx.HTTPStatusError as error:
            status = "reauth_required" if error.response.status_code == 401 else "failed"
        except LeaseLost:
            stage, status = "coordination", "failed"
        except Exception as error:
            if stage == "extraction" and isinstance(error, SQLAlchemyError):
                stage = "persistence"
            _LOGGER.warning("Mailbox synchronization failed (%s).", type(error).__name__)
            status = "failed"
        with self._lock:
            self._state = SyncJobState(
                state=status, job_id=job_id,
                failed_stage=stage if status in {"failed", "reauth_required"} else failed_stage,
            )

    def close(self) -> None:
        with self._lock:
            self._stop.set()
        self._worker.shutdown(cancel_futures=True)
