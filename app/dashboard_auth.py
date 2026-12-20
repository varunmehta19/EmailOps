"""Microsoft browser login for the local dashboard."""

from datetime import timedelta
import hashlib
import logging
import os
import re
from secrets import compare_digest, token_urlsafe
from threading import Lock
from urllib.parse import parse_qs, urlparse

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool
import jwt
import msal

from app.dashboard_sessions import ABSOLUTE_SECONDS, COOKIE
from app.local_api_security import API_PORT


DASHBOARD_ORIGIN = "http://localhost:8501"
AUTH_ORIGIN = f"http://localhost:{API_PORT}"
CALLBACK = f"{AUTH_ORIGIN}/auth/callback"
FLOW_COOKIE = "emailops_oauth"
PROVIDER_ORIGINS = {"https://login.microsoftonline.com", "https://login.live.com"}
_AUTHORITY = "https://login.microsoftonline.com/consumers"
_TENANT = "9188040d-6c67-4c5b-b112-36a304b66dad"
_ISSUER = f"https://login.microsoftonline.com/{_TENANT}/v2.0"
_FLOW_LIFETIME = timedelta(minutes=5)
_REQUIRED_CLAIMS = ("exp", "iat", "nbf", "iss", "aud", "sub", "oid", "tid", "nonce")
_OAUTH_ERRORS = frozenset({
    "access_denied", "interaction_required", "login_required", "consent_required",
    "invalid_request", "invalid_client", "invalid_grant", "unauthorized_client",
    "invalid_scope", "unsupported_grant_type", "server_error", "temporarily_unavailable",
})
_LOGGER = logging.getLogger(__name__)

router = APIRouter(prefix="/auth")


class SignInFailure(ValueError):
    """Carry only application-selected diagnostics across the callback boundary."""

    def __init__(self, stage, reason, *, provider_code=None):
        super().__init__(reason)
        self.stage = stage
        self.reason = reason
        self.provider_code = provider_code


def _microsoft_error_code(payload):
    codes = payload.get("error_codes")
    if isinstance(codes, list):
        for code in codes:
            if type(code) is int and 10000 <= code <= 9999999:
                return code
    description = payload.get("error_description")
    if isinstance(description, str):
        match = re.match(r"AADSTS([0-9]{5,7})\b", description)
        if match:
            return int(match[1])
    return None


def _failed(stage, reason, *, provider_code=None, status="failed"):
    if provider_code is None:
        _LOGGER.warning("Dashboard sign-in failed stage=%s reason=%s", stage, reason)
    else:
        _LOGGER.warning("Dashboard sign-in failed stage=%s reason=%s microsoft_code=AADSTS%s",
                        stage, reason, provider_code)
    return _redirect(status)


class MicrosoftDashboardLogin:
    def begin(self):
        client_id = os.getenv("MICROSOFT_CLIENT_ID")
        if not client_id:
            raise RuntimeError("Dashboard sign-in configuration is missing.")
        client = msal.PublicClientApplication(
            client_id, authority=_AUTHORITY, timeout=10, exclude_scopes=["offline_access"],
        )
        flow = client.initiate_auth_code_flow(
            [], redirect_uri=CALLBACK, response_mode="form_post", prompt="select_account",
        )
        destination = urlparse(flow["auth_uri"])
        if destination.scheme != "https" or destination.netloc != "login.microsoftonline.com":
            raise ValueError("Unexpected Microsoft sign-in destination.")
        return client, flow

    def complete(self, transaction, response):
        client, flow = transaction
        try:
            result = client.acquire_token_by_auth_code_flow(flow, response)
        except ValueError:
            raise SignInFailure("code_exchange", "msal_response_validation") from None
        except Exception:
            raise SignInFailure("code_exchange", "request_failed") from None
        token = result.get("id_token")
        if not token:
            error = result.get("error")
            reason = error if isinstance(error, str) and error in _OAUTH_ERRORS else "missing_id_token"
            raise SignInFailure("code_exchange", reason, provider_code=_microsoft_error_code(result))
        try:
            keys = jwt.PyJWKClient(f"{_AUTHORITY}/discovery/v2.0/keys", timeout=10)
            key = keys.get_signing_key_from_jwt(token).key
        except jwt.PyJWKClientConnectionError:
            raise SignInFailure("signing_keys", "unavailable") from None
        except jwt.InvalidTokenError:
            raise SignInFailure("token_validation", "invalid_token_header") from None
        except Exception:
            raise SignInFailure("signing_keys", "key_not_resolved") from None
        try:
            claims = jwt.decode(
                token, key, algorithms=["RS256"], issuer=_ISSUER, audience=client.client_id,
                options={"strict_aud": True, "require": _REQUIRED_CLAIMS},
            )
        except jwt.MissingRequiredClaimError as error:
            reason = f"missing_claim_{error.claim}" if error.claim in _REQUIRED_CLAIMS else "missing_claim"
            raise SignInFailure("token_validation", reason) from None
        except jwt.InvalidTokenError as error:
            reason = {
                jwt.InvalidSignatureError: "invalid_signature",
                jwt.InvalidAudienceError: "invalid_audience",
                jwt.InvalidIssuerError: "invalid_issuer",
                jwt.ExpiredSignatureError: "expired",
                jwt.ImmatureSignatureError: "not_yet_valid",
            }.get(type(error), "invalid_token")
            raise SignInFailure("token_validation", reason) from None
        expected_nonce = hashlib.sha256(flow["nonce"].encode("ascii")).hexdigest()
        if claims["tid"] != _TENANT:
            raise SignInFailure("token_validation", "invalid_tenant")
        if claims["nonce"] != expected_nonce:
            raise SignInFailure("token_validation", "invalid_nonce")
        if not isinstance(claims["oid"], str) or not claims["oid"]:
            raise SignInFailure("token_validation", "invalid_object_id")
        return claims["oid"].casefold()


class BrowserLoginFlows:
    def __init__(self, provider, clock):
        self.provider = provider
        self.clock = clock
        self._pending = {}
        self._lock = Lock()

    def begin(self, existing):
        with self._lock:
            now = self.clock()
            self._pending = {key: row for key, row in self._pending.items() if now < row[0]}
            if existing in self._pending:
                return existing, self._pending[existing][1][1]["auth_uri"]
            if len(self._pending) >= 8:
                raise RuntimeError("Too many pending sign-ins.")
            transaction = self.provider.begin()
            browser_key = token_urlsafe(32)
            self._pending[browser_key] = (now + _FLOW_LIFETIME, transaction)
            return browser_key, transaction[1]["auth_uri"]

    def complete(self, browser_key, response):
        with self._lock:
            if not browser_key:
                raise SignInFailure("browser_binding", "missing_flow_cookie")
            row = self._pending.get(browser_key)
            if not row:
                raise SignInFailure("browser_binding", "unknown_or_used_flow")
            if self.clock() >= row[0]:
                self._pending.pop(browser_key)
                raise SignInFailure("browser_binding", "expired_flow")
            expected = row[1][1]["state"]
            returned = response.get("state", "")
            if not returned.isascii() or not compare_digest(expected, returned):
                raise SignInFailure("state_validation", "missing_state" if not returned else "state_mismatch")
            self._pending.pop(browser_key)
        if "error" in response:
            reason = response["error"] if response["error"] in _OAUTH_ERRORS else "provider_error"
            raise SignInFailure("provider_callback", reason, provider_code=_microsoft_error_code(response))
        if not response.get("code"):
            raise SignInFailure("provider_callback", "missing_code")
        return self.provider.complete(row[1], response)


def _redirect(status=None):
    response = RedirectResponse(DASHBOARD_ORIGIN + (f"/?login={status}" if status else "/"), status_code=303)
    response.headers["Referrer-Policy"] = "no-referrer"
    response.delete_cookie(FLOW_COOKIE, path="/auth", secure=True, httponly=True, samesite="none")
    return response


@router.post("/start")
def start(request: Request):
    sessions = request.app.state.dashboard_sessions
    if sessions.validate(request.cookies.get(COOKIE)):
        return _redirect()
    try:
        if not request.app.state.authorized_dashboard_binding():
            return _redirect("setup")
        browser_key, target = request.app.state.browser_login.begin(request.cookies.get(FLOW_COOKIE))
    except Exception:
        return _failed("login_start", "setup_or_provider_failure")
    response = RedirectResponse(target, status_code=303, headers={"Referrer-Policy": "no-referrer"})
    response.set_cookie(FLOW_COOKIE, browser_key, max_age=300, path="/auth", secure=True,
                        httponly=True, samesite="none")
    return response


@router.post("/callback")
async def callback(request: Request):
    if request.headers.get("content-type", "").partition(";")[0] != "application/x-www-form-urlencoded":
        return _failed("callback_form", "unexpected_content_type")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 16384:
            return _failed("callback_form", "body_too_large")
        body.extend(chunk)
    try:
        fields = parse_qs(body.decode("ascii"), keep_blank_values=True, max_num_fields=12)
        if any(len(values) != 1 for values in fields.values()):
            return _failed("callback_form", "duplicate_fields")
    except ValueError:
        return _failed("callback_form", "malformed_fields")
    try:
        return await run_in_threadpool(_complete, request, {field: values[0] for field, values in fields.items()})
    except SignInFailure as error:
        return _failed(error.stage, error.reason, provider_code=error.provider_code)
    except Exception:
        return _failed("callback", "unexpected_internal_failure")


def _complete(request, fields):
    oid = request.app.state.browser_login.complete(request.cookies.get(FLOW_COOKIE), fields)
    try:
        binding = request.app.state.authorized_dashboard_binding()
    except Exception:
        return _failed("account_binding", "binding_unavailable")
    if not binding or oid != binding[0]:
        return _failed("account_binding", "account_mismatch" if binding else "missing_binding", status="denied")
    sessions = request.app.state.dashboard_sessions
    try:
        session = sessions.issue(binding)
        sessions.revoke(request.cookies.get(COOKIE))
    except Exception:
        return _failed("session_store", "session_creation_failed")
    response = _redirect()
    response.set_cookie(COOKIE, session, max_age=ABSOLUTE_SECONDS, secure=True, httponly=True, samesite="lax")
    return response


@router.get("/clear")
def clear(request: Request):
    response = _redirect()
    if not request.app.state.dashboard_sessions.validate(request.cookies.get(COOKIE)):
        response.delete_cookie(COOKIE, secure=True, httponly=True, samesite="lax")
    return response


@router.get("/session")
def status():
    return {"authenticated": True}


@router.post("/activity")
def activity():
    return {"authenticated": True}


@router.post("/logout")
def logout(request: Request):
    request.app.state.dashboard_sessions.revoke(request.state.dashboard_token)
    return JSONResponse({"authenticated": False})
