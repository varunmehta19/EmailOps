"""Loopback-only FastAPI boundary for the local EmailOps application."""

from collections.abc import Callable
from contextlib import asynccontextmanager
from datetime import datetime
import logging
import re
from secrets import compare_digest
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api_dependencies import DatabaseSession, lookup_account
from app.auth import CALENDAR_SCOPE
from app.calendar_api import router as calendar_router
from app.calendar_sync import CalendarSync
from app.database import SessionLocal, engine
from app.dashboard_auth import (
    AUTH_ORIGIN, DASHBOARD_ORIGIN, PROVIDER_ORIGINS, BrowserLoginFlows, MicrosoftDashboardLogin,
    router as auth_router,
)
from app.dashboard_sessions import DashboardSessions, SESSION_HEADER
from app.local_account import AccountConflict, LocalSignIn, SignInState, cached_account_address, cached_account_binding
from app.local_api_security import API_HOST, API_TOKEN_HEADER, local_api_token
from app.notification_api import router as notification_router
from app.sync_jobs import SyncCoordinator
from app.task_api import router as task_router
from app.task_timing import ist_now
from app.workspace_api import router as workspace_router
from app.work_scheduler import WorkScheduler


_LOGGER = logging.getLogger(__name__)
_LOOPBACK_HOST = re.compile(r"(?:127\.0\.0\.1|localhost)(?::[0-9]{1,5})?", re.I)


class AccountStatus(BaseModel):
    state: Literal["connected", "disconnected", "awaiting_sync", "conflict", "reauth_required"]
    email: str | None = None


def create_app(
    *, sessions: Callable[[], Session] = SessionLocal,
    account_reader: Callable[[], str | None] = cached_account_address,
    sign_in_factory: Callable[[], LocalSignIn] = LocalSignIn,
    sync_factory: Callable[[], SyncCoordinator] = SyncCoordinator,
    token_loader: Callable[[], str] | None = None,
    clock: Callable[[], datetime] = ist_now,
    enable_scheduler: bool = False,
    dashboard_sessions=None,
    browser_login=None,
    calendar_sign_in_factory=None,
    calendar_sync=None,
) -> FastAPI:
    def verified_binding():
        binding = cached_account_binding()
        if not binding or account_reader() != binding[2]:
            return None
        with sessions() as session:
            return binding if lookup_account(session, binding[2]) else None

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        application.state.token = (token_loader or (lambda: local_api_token(create=True)))()
        application.state.sign_in = sign_in_factory()
        application.state.calendar_sign_in = (
            calendar_sign_in_factory() if calendar_sign_in_factory is not None else LocalSignIn(scopes=[CALENDAR_SCOPE])
        )
        application.state.dashboard_sessions = (
            dashboard_sessions if dashboard_sessions is not None
            else DashboardSessions(binding=verified_binding, clock=clock)
        )
        application.state.authorized_dashboard_binding = application.state.dashboard_sessions.binding
        application.state.browser_login = BrowserLoginFlows(browser_login or MicrosoftDashboardLogin(), clock)
        application.state.sync_jobs = sync_factory()
        application.state.calendar_worker = (
            calendar_sync if calendar_sync is not None else CalendarSync(sessions, clock, scheduled=True)
        )
        scheduler = WorkScheduler(
            sessions, account_reader, application.state.sync_jobs, clock,
            calendar=application.state.calendar_worker,
        ) if enable_scheduler else None
        try:
            if scheduler is not None:
                scheduler.start(engine)
            yield
        finally:
            if scheduler is not None:
                scheduler.close()
            application.state.sync_jobs.close()
            application.state.sign_in.close()
            application.state.calendar_sign_in.close()
            if sessions is SessionLocal:
                engine.dispose()

    application = FastAPI(
        title="EmailOps", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan,
    )
    application.state.sessions = sessions
    application.state.account_reader = account_reader
    application.state.clock = clock
    application.include_router(task_router)
    application.include_router(workspace_router)
    application.include_router(notification_router)
    application.include_router(auth_router)
    application.include_router(calendar_router)

    @application.middleware("http")
    async def local_access(request: Request, call_next):
        host_headers = request.headers.getlist("host")
        path, method = request.url.path, request.method
        browser_route = (method, path) in {
            ("POST", "/auth/start"), ("POST", "/auth/callback"), ("GET", "/auth/clear"),
        }
        origin = request.headers.getlist("origin")
        allowed_origins = (
            {DASHBOARD_ORIGIN} if path == "/auth/start"
            # Browsers can serialize Origin as null on an HTTPS-to-HTTP form
            # post. The callback still requires its browser cookie and state.
            else PROVIDER_ORIGINS | {"null"} if path == "/auth/callback" else set()
        )
        if (
            request.client is None or request.client.host != API_HOST
            or len(host_headers) != 1 or not _LOOPBACK_HOST.fullmatch(host_headers[0])
            or (browser_route and host_headers[0] != AUTH_ORIGIN.removeprefix("http://"))
            or (origin and (len(origin) != 1 or origin[0] not in allowed_origins or not browser_route))
            or (browser_route and method == "POST" and not origin)
        ):
            return JSONResponse({"detail": "Local access only."}, status_code=403,
                                headers={"Cache-Control": "no-store"})
        if path != "/health" and not browser_route:
            supplied = request.headers.getlist(API_TOKEN_HEADER)
            if len(supplied) != 1 or not supplied[0].isascii() or not compare_digest(
                supplied[0], request.app.state.token
            ):
                return JSONResponse({"detail": "Local client authorization required."}, status_code=401,
                                    headers={"Cache-Control": "no-store"})
        try:
            if path != "/health" and not browser_route:
                credentials = request.headers.getlist(SESSION_HEADER)
                dashboard_token = credentials[0] if len(credentials) == 1 else None
                authenticated = request.app.state.dashboard_sessions.validate(
                    dashboard_token, activity=method in {"POST", "PATCH"} and path != "/auth/logout",
                )
                if not authenticated:
                    return JSONResponse({"detail": "Dashboard sign-in required."}, status_code=401,
                                        headers={"Cache-Control": "no-store"})
                request.state.dashboard_token = dashboard_token
                if isinstance(authenticated, tuple):
                    request.state.dashboard_account = authenticated[2]
            response = await call_next(request)
        except Exception as error:
            _LOGGER.warning("Local API request failed (%s).", type(error).__name__)
            response = JSONResponse({"detail": "The local operation could not be completed."}, status_code=500)
        response.headers["Cache-Control"] = "no-store"
        return response

    @application.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, _error: RequestValidationError):
        return JSONResponse({"detail": "Invalid request."}, status_code=422)

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @application.get("/account")
    def account_status(request: Request, session: DatabaseSession) -> AccountStatus:
        try:
            address = getattr(request.state, "dashboard_account", None) or account_reader()
        except AccountConflict:
            return AccountStatus(state="conflict")
        if address is None:
            return AccountStatus(state="disconnected")
        if request.app.state.sync_jobs.snapshot(address).state == "reauth_required":
            return AccountStatus(state="reauth_required", email=address)
        account = lookup_account(session, address)
        return AccountStatus(state="connected" if account else "awaiting_sync", email=address)

    @application.post("/account/sign-in", status_code=202)
    def start_sign_in(request: Request) -> SignInState:
        try:
            address = getattr(request.state, "dashboard_account", None) or account_reader()
        except AccountConflict:
            raise HTTPException(409, "The Outlook account could not be identified.") from None
        jobs = request.app.state.sync_jobs
        if address is not None and jobs.snapshot(address).state != "reauth_required":
            raise HTTPException(409, "An Outlook account is already connected.")
        state = request.app.state.sign_in.start()
        request.app.state.reconnecting_address = address
        return state

    @application.get("/account/sign-in")
    def sign_in_status(request: Request) -> SignInState:
        state = request.app.state.sign_in.snapshot()
        address = getattr(request.app.state, "reconnecting_address", None)
        if address and state.state == "complete":
            request.app.state.sync_jobs.clear_reauthentication(address)
            request.app.state.reconnecting_address = None
        return state

    return application


app = create_app(enable_scheduler=True)
