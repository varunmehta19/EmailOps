"""Test protected loopback access with mock account and device sign-in."""

import json
import logging
from threading import Event
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from msal_extensions import FilePersistenceWithDataProtection

from app import api_server
from app.api import create_app as create_protected_app
from app.api_dependencies import ConnectedAccount
from app.local_account import AccountConflict, LocalSignIn, cached_account_address
from app.local_api_security import API_TOKEN_HEADER, local_api_token
from app.dashboard_sessions import SESSION_HEADER
from app.models import User
from test_preprocessing_integration import database_context


_TOKEN = "synthetic-local-api-credential"
_BROWSER_TOKEN = "synthetic-legacy-test-session"
_HEADERS = {API_TOKEN_HEADER: _TOKEN, SESSION_HEADER: _BROWSER_TOKEN}
_ADDRESS = "synthetic-api-mailbox@example.invalid"


class ExistingTestSession:
    """Explicit fake for pre-existing independent account and task fixtures."""

    def validate(self, token, *, activity=False):
        return token == _BROWSER_TOKEN

    def binding(self):
        return None


def create_app(**options):
    options.setdefault("dashboard_sessions", ExistingTestSession())
    return create_protected_app(**options)


def test_launcher_binds_single_loopback_worker_and_suppresses_transport_logs(monkeypatch):
    config = {}
    monkeypatch.setattr(api_server.uvicorn, "run", lambda application, **settings: config.update(settings))
    names = ("httpx", "httpx2", "httpcore", "msal")
    for name in names:
        monkeypatch.setattr(logging.getLogger(name), "level", logging.INFO)
    api_server.main()
    assert config["host"] == "127.0.0.1" and config["workers"] == 1
    assert not config["access_log"] and not config["proxy_headers"]
    assert all(logging.getLogger(name).level == logging.WARNING for name in names)


def _client(application, **options):
    return TestClient(application, **(
        {"base_url": "http://127.0.0.1", "client": ("127.0.0.1", 51000)} | options
    ))


def test_health_is_local_and_account_data_needs_client_token():
    application = create_app(account_reader=lambda: None, token_loader=lambda: _TOKEN)
    with _client(application) as client:
        assert client.get("/health").json() == {"status": "ok"}
        assert client.get("/account").status_code == 401
        assert client.get("/account", headers={API_TOKEN_HEADER: "wrong"}).status_code == 401
        assert client.get("/account", headers={**_HEADERS, "Origin": "http://invalid.example"}).status_code == 403
        assert client.get("/health", headers={"Host": "example.invalid"}).status_code == 403
        reply = client.get("/account", headers=_HEADERS)
        assert reply.json() == {"state": "disconnected", "email": None}
        assert reply.headers["Cache-Control"] == "no-store"
        assert client.get("/openapi.json", headers=_HEADERS).status_code == 404
    with _client(application, client=("192.0.2.1", 51000)) as outside:
        assert outside.get("/health", headers={"X-Forwarded-For": "127.0.0.1"}).status_code == 403


def test_only_the_cached_mailbox_selects_a_database_account(database_context):
    sessions, account_id = database_context
    with sessions.begin() as session:
        session.get(User, account_id).ms_email = _ADDRESS
    cached = [_ADDRESS]
    application = create_app(
        sessions=sessions, account_reader=lambda: cached[0], token_loader=lambda: _TOKEN,
    )

    @application.get("/test-only")
    def protected_account(account: ConnectedAccount):
        return {"email": account.ms_email}

    with _client(application, headers=_HEADERS) as client:
        assert client.get("/account").json() == {"state": "connected", "email": _ADDRESS}
        assert client.get("/test-only?user_id=123456").json() == {"email": _ADDRESS}
        cached[0] = "different@example.invalid"
        assert client.get("/account").json() == {
            "state": "awaiting_sync", "email": "different@example.invalid",
        }
        assert client.get("/test-only").status_code == 409
        cached[0] = None
        assert client.get("/test-only").status_code == 401


def test_conflict_and_raw_errors_are_sanitized(caplog):
    def conflicting():
        raise AccountConflict("Private account cache details")

    application = create_app(account_reader=conflicting, token_loader=lambda: _TOKEN)
    with _client(application, headers=_HEADERS) as client:
        assert client.get("/account").json() == {"state": "conflict", "email": None}
        assert client.post("/account/sign-in").status_code == 409
    assert "Private account cache details" not in caplog.text

    def unavailable():
        raise RuntimeError("Sensitive exception details")

    application = create_app(account_reader=unavailable, token_loader=lambda: _TOKEN)
    with _client(application, headers=_HEADERS) as client:
        response = client.get("/account")
        assert response.status_code == 500
        assert "Sensitive exception details" not in response.text
    assert "Sensitive exception details" not in caplog.text


def test_device_sign_in_refuses_to_add_another_account():
    def unexpected():
        pytest.fail("The sign-in worker must remain idle for a connected account.")

    signin = LocalSignIn(unexpected)
    application = create_app(account_reader=lambda: _ADDRESS, sign_in_factory=lambda: signin,
                             token_loader=lambda: _TOKEN)
    with _client(application, headers=_HEADERS) as client:
        assert client.post("/account/sign-in").status_code == 409
        assert client.get("/account/sign-in").json()["state"] == "idle"


def test_explicit_sign_in_exposes_only_ephemeral_user_fields():
    reached = Event()
    release = Event()
    flow = {
        "user_code": "MOCK-CODE", "verification_uri": "https://microsoft.com/devicelogin",
        "device_code": "private-device-code", "message": "never log this",
    }

    def acquire(device_flow):
        assert device_flow is flow
        reached.set()
        assert release.wait(5)
        return {"access_token": "private-access-token"}

    auth = SimpleNamespace(scopes=["Mail.Read", "User.Read"], client=SimpleNamespace(
        initiate_device_flow=lambda **options: flow, acquire_token_by_device_flow=acquire,
    ))
    signin = LocalSignIn(lambda: auth)
    application = create_app(
        account_reader=lambda: None, sign_in_factory=lambda: signin, token_loader=lambda: _TOKEN,
    )
    with _client(application, headers=_HEADERS) as client:
        try:
            assert not reached.is_set()
            assert client.post("/account/sign-in").status_code == 202
            assert reached.wait(4)
            waiting = client.get("/account/sign-in").json()
            assert waiting == {
                "state": "waiting", "verification_url": flow["verification_uri"], "user_code": "MOCK-CODE",
            }
            assert client.post("/account/sign-in").json() == waiting
        finally:
            release.set()
    assert signin.snapshot().model_dump() == {
        "state": "complete", "verification_url": None, "user_code": None,
    }


def test_dpapi_client_token_and_account_cache_are_distinct(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("MICROSOFT_CLIENT_ID", "synthetic-client")
    directory = tmp_path / "EmailOps"
    assert cached_account_address() is None
    client_token = local_api_token(create=True)
    assert local_api_token() == client_token
    assert client_token.encode() not in (directory / "local_api_token.bin").read_bytes()
    persistence = FilePersistenceWithDataProtection(str(directory / "msal_token_cache.bin"))
    account = {"home_account_id": "synthetic-id", "environment": "synthetic", "username": _ADDRESS}
    refresh = {**account, "client_id": "synthetic-client", "secret": "synthetic"}
    persistence.save(json.dumps({"Account": {"account": account}, "RefreshToken": {"refresh": refresh}}))
    assert cached_account_address() == _ADDRESS
    other = {**account, "home_account_id": "other-id", "username": "other@example.invalid"}
    persistence.save(json.dumps({
        "Account": {"account": account, "other": other},
        "RefreshToken": {"refresh": refresh, "other": {**refresh, **other}},
    }))
    with pytest.raises(AccountConflict):
        cached_account_address()
