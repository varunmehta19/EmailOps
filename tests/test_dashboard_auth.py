"""Exercise actual application session and callback guards with a fake provider."""

from datetime import datetime, timedelta, timezone
from hashlib import sha256
from types import SimpleNamespace
from unittest.mock import Mock
from urllib.parse import urlencode

from fastapi.testclient import TestClient
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
import jwt

from app import api as local_api
from app.api import create_app
from app.dashboard_auth import (
    AUTH_ORIGIN, DASHBOARD_ORIGIN, FLOW_COOKIE, MicrosoftDashboardLogin, SignInFailure, _ISSUER, _TENANT,
)
from app.dashboard_sessions import COOKIE, SESSION_HEADER, DashboardSessions
from app.local_api_security import API_TOKEN_HEADER


_BINDING = ("synthetic-subject", "synthetic-home", "workspace@example.invalid")
_KEY = {API_TOKEN_HEADER: "test-service-key"}


class Provider:
    def __init__(self):
        self.attempts = 0
        self.codes = []

    def begin(self):
        self.attempts += 1
        return None, {"state": "synthetic-state", "auth_uri": "https://login.microsoftonline.com/example"}

    def complete(self, transaction, fields):
        self.codes.append(fields.get("code"))
        return _BINDING[0] if fields.get("code") == "authorized" else "other-subject"


@pytest.fixture
def login(tmp_path):
    clock = [datetime(2026, 12, 19, tzinfo=timezone.utc)]
    binding = [_BINDING]
    provider = Provider()
    sessions = DashboardSessions(directory=tmp_path, clock=lambda: clock[0], binding=lambda: binding[0])
    app = create_app(clock=lambda: clock[0], dashboard_sessions=sessions, browser_login=provider,
                     token_loader=lambda: _KEY[API_TOKEN_HEADER], account_reader=lambda: None)
    with TestClient(app, base_url=AUTH_ORIGIN, client=("127.0.0.1", 51000), follow_redirects=False) as client:
        yield client, sessions, provider, clock, binding


def _begin(client):
    return client.post("/auth/start", headers={"Origin": DASHBOARD_ORIGIN})


def _callback(client, cookie, *, state="synthetic-state", code="authorized",
              origin="https://login.microsoftonline.com"):
    return client.post(
        "/auth/callback", content=urlencode({"state": state, "code": code}),
        headers={"Origin": origin,
                 "Content-Type": "application/x-www-form-urlencoded", "Cookie": f"{FLOW_COOKIE}={cookie}"},
    )


@pytest.mark.parametrize("origin", ["https://login.microsoftonline.com", "null"])
def test_callback_requires_browser_and_state_then_revokes_on_logout(login, origin, caplog):
    client, _, provider, _, _ = login
    assert client.get("/account", headers=_KEY).status_code == 401
    assert client.post("/auth/start").status_code == 403
    start = _begin(client)
    assert all(value in start.headers["set-cookie"] for value in ("HttpOnly", "Secure", "SameSite=none"))
    browser = start.cookies[FLOW_COOKIE]
    assert _callback(client, "forged", origin=origin).headers["location"].endswith("login=failed")
    assert _callback(client, browser, state="forged", origin=origin).headers["location"].endswith("login=failed")
    assert "stage=browser_binding reason=unknown_or_used_flow" in caplog.text
    assert "stage=state_validation reason=state_mismatch" in caplog.text
    assert browser not in caplog.text and "synthetic-state" not in caplog.text
    assert not provider.codes
    result = _callback(client, browser, origin=origin)
    assert result.headers["location"] == DASHBOARD_ORIGIN + "/"
    assert any("SameSite=lax" in line and "HttpOnly" in line for line in result.headers.get_list("set-cookie"))
    session = result.cookies[COOKIE]
    headers = {**_KEY, SESSION_HEADER: session}
    assert client.get("/auth/session", headers=headers).json() == {"authenticated": True}
    assert _callback(client, browser, origin=origin).headers["location"].endswith("login=failed")
    assert provider.codes == ["authorized"]
    assert client.get("/auth/logout", headers=headers).status_code == 405
    assert client.post("/auth/logout", headers={**headers, "Origin": "https://example.invalid"}).status_code == 403
    assert client.post("/auth/logout", headers=headers).json() == {"authenticated": False}
    assert client.get("/auth/session", headers=headers).status_code == 401


def test_null_origin_exception_is_limited_to_canonical_loopback_callback(login):
    client, _, provider, _, _ = login
    origin = {"Origin": "null"}
    assert client.post("/auth/start", headers=origin).status_code == 403
    assert client.post("/auth/logout", headers={**_KEY, **origin}).status_code == 403
    assert client.get("/auth/callback", headers=origin).status_code == 403
    assert client.post("/auth/callback", headers={**origin, "Host": "127.0.0.1:8765"}).status_code == 403
    assert client.post("/auth/callback", headers={**origin, "Host": "localhost:8501"}).status_code == 403
    assert client.post("/auth/callback").status_code == 403
    assert _callback(client, "forged", origin="https://untrusted.invalid").status_code == 403
    external = TestClient(client.app, base_url=AUTH_ORIGIN, client=("192.0.2.1", 51000))
    try:
        assert external.post("/auth/callback", headers=origin).status_code == 403
    finally:
        external.close()
    assert not provider.codes


def test_wrong_account_and_expired_callback_cannot_get_session(login):
    client, _, provider, clock, _ = login
    start = _begin(client)
    browser = start.cookies[FLOW_COOKIE]
    denial = _callback(client, browser, code="other")
    assert denial.headers["location"].endswith("login=denied") and COOKIE not in denial.cookies
    next_start = _begin(client)
    clock[0] += timedelta(minutes=5)
    assert _callback(client, next_start.cookies[FLOW_COOKIE]).headers["location"].endswith("login=failed")
    assert provider.codes == ["other"]


def test_session_is_runtime_bound_but_idle_and_absolute_lifetimes_are_independent(login, tmp_path):
    client, sessions, _, clock, binding = login
    token = sessions.issue(_BINDING)
    headers = {**_KEY, SESSION_HEADER: token}
    restarted = DashboardSessions(directory=tmp_path, clock=lambda: clock[0], binding=lambda: binding[0])
    assert restarted.validate(token) is None
    assert sessions.validate(token)
    clock[0] += timedelta(hours=23)
    assert client.get("/auth/session", headers=headers).status_code == 200
    clock[0] += timedelta(hours=1)
    assert client.get("/auth/session", headers=headers).status_code == 401
    token = sessions.issue(_BINDING)
    for _ in range(7):
        clock[0] += timedelta(hours=23)
        assert sessions.validate(token, activity=True)
    clock[0] += timedelta(hours=7)
    assert sessions.validate(token) is None
    token = sessions.issue(_BINDING)
    binding[0] = ("changed", "changed", _BINDING[2])
    assert sessions.validate(token) is None


def test_microsoft_identity_checks_signature_audience_issuer_expiry_and_nonce(monkeypatch):
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(jwt, "PyJWKClient", lambda *args, **kwargs: SimpleNamespace(
        get_signing_key_from_jwt=lambda token: SimpleNamespace(key=private.public_key()),
    ))
    now = datetime.now(timezone.utc)
    claims = {
        "aud": "synthetic-client", "iss": _ISSUER, "tid": _TENANT, "sub": "subject",
        "oid": "authorized-object", "nonce": sha256(b"synthetic-nonce").hexdigest(),
        "iat": now, "nbf": now, "exp": now + timedelta(minutes=5),
    }
    client = SimpleNamespace(client_id=claims["aud"])
    flow = {"nonce": "synthetic-nonce"}
    provider = MicrosoftDashboardLogin()
    for changes, key, error in (
        ({}, private, None),
        ({}, other, "invalid_signature"),
        ({"aud": "another-client"}, private, "invalid_audience"),
        ({"iss": "https://another.invalid"}, private, "invalid_issuer"),
        ({"exp": now - timedelta(seconds=1)}, private, "expired"),
        ({"nonce": "another-nonce"}, private, "invalid_nonce"),
    ):
        token = jwt.encode(claims | changes, key, algorithm="RS256")
        client.acquire_token_by_auth_code_flow = lambda received_flow, fields: {"id_token": token}
        if error:
            with pytest.raises(SignInFailure) as failure:
                provider.complete((client, flow), {})
            assert (failure.value.stage, failure.value.reason) == ("token_validation", error)
        else:
            assert provider.complete((client, flow), {}) == claims["oid"]


def test_code_exchange_logs_only_safe_microsoft_error_category_and_code(login, monkeypatch, caplog):
    client, _, provider, _, _ = login
    result = {
        "error": "invalid_client",
        "error_codes": [7000218],
        "error_description": "private user or provider diagnostic",
    }
    msal_client = SimpleNamespace(acquire_token_by_auth_code_flow=lambda *args: result)
    actual = MicrosoftDashboardLogin()
    monkeypatch.setattr(provider, "complete", lambda tx, response: actual.complete((msal_client, tx[1]), response))
    start = _begin(client)
    failure = _callback(client, start.cookies[FLOW_COOKIE], code="private-test-code")
    assert failure.headers["location"].endswith("login=failed")
    assert "stage=code_exchange reason=invalid_client microsoft_code=AADSTS7000218" in caplog.text
    assert "private" not in caplog.text


def test_callback_logs_missing_cookie_and_provider_error_without_private_details(login, caplog):
    client, _, provider, _, _ = login
    headers = {"Origin": "null", "Content-Type": "application/x-www-form-urlencoded"}
    body = urlencode({"state": "synthetic-state", "error": "access_denied",
                      "error_description": "AADSTS65001: private diagnostic"})
    assert client.post("/auth/callback", content=body, headers=headers).status_code == 303
    assert "stage=browser_binding reason=missing_flow_cookie" in caplog.text
    key = _begin(client).cookies[FLOW_COOKIE]
    response = client.post("/auth/callback", content=body, headers={**headers, "Cookie": f"{FLOW_COOKIE}={key}"})
    assert response.headers["location"].endswith("login=failed")
    assert "stage=provider_callback reason=access_denied microsoft_code=AADSTS65001" in caplog.text
    assert "private diagnostic" not in caplog.text and key not in caplog.text
    assert not provider.codes


def test_scheduler_lifecycle_is_independent_of_dashboard_sign_in_and_out(tmp_path, monkeypatch):
    scheduler = Mock()
    monkeypatch.setattr(local_api, "WorkScheduler", Mock(return_value=scheduler))
    clock = lambda: datetime(2026, 12, 20, tzinfo=timezone.utc)
    sessions = DashboardSessions(directory=tmp_path, clock=clock, binding=lambda: _BINDING)
    app = create_app(dashboard_sessions=sessions, clock=clock, account_reader=lambda: None,
                     token_loader=lambda: _KEY[API_TOKEN_HEADER], enable_scheduler=True)
    with TestClient(app, base_url=AUTH_ORIGIN, client=("127.0.0.1", 51000)) as client:
        assert client.get("/auth/session", headers=_KEY).status_code == 401
        scheduler.start.assert_called_once()
        headers = {**_KEY, SESSION_HEADER: sessions.issue(_BINDING)}
        assert client.post("/auth/logout", headers=headers).status_code == 200
        assert client.get("/auth/session", headers=headers).status_code == 401
        scheduler.start.assert_called_once()
        scheduler.close.assert_not_called()
    scheduler.close.assert_called_once()
