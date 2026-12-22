"""Read the local MSAL identity and manage explicit device sign-in."""

import os
import re
import json
from concurrent.futures import ThreadPoolExecutor
from secrets import token_hex
from threading import Lock
from typing import Literal

import msal
from msal_extensions import CrossPlatLock, FilePersistenceWithDataProtection, PersistedTokenCache
from pydantic import BaseModel

from app.auth import MICROSOFT_SCOPES
from app.local_paths import local_app_directory


class AccountConflict(RuntimeError):
    """The local cache does not identify a unique Outlook account."""


def _cached_account() -> dict | None:
    path = local_app_directory() / "msal_token_cache.bin"
    client_id = os.getenv("MICROSOFT_CLIENT_ID")
    if not client_id or not path.is_file():
        return None
    cache = PersistedTokenCache(FilePersistenceWithDataProtection(str(path)))
    credentials = msal.TokenCache.CredentialType
    refresh_ids = {
        (record.get("home_account_id"), record.get("environment"))
        for record in cache.search(credentials.REFRESH_TOKEN, query={"client_id": client_id})
    }
    accounts = {
        (entry["home_account_id"], entry["username"].strip().casefold()): entry
        for entry in cache.search(credentials.ACCOUNT)
        if (entry.get("home_account_id"), entry.get("environment")) in refresh_ids
        and isinstance(entry.get("home_account_id"), str)
        and isinstance(entry.get("username"), str) and "@" in entry["username"]
    }
    if len(accounts) > 1:
        raise AccountConflict("Multiple Outlook accounts are available.")
    return next(iter(accounts.values()), None)


def cached_account_address() -> str | None:
    account = _cached_account()
    return account["username"].strip().casefold() if account else None


def cached_account_binding() -> tuple[str, str, str] | None:
    account = _cached_account()
    if not account or account.get("environment") != "login.microsoftonline.com":
        return None
    oid = account.get("local_account_id")
    home = account["home_account_id"]
    if not isinstance(oid, str) or not re.fullmatch(r"[0-9a-fA-F-]{36}", oid):
        return None
    return oid.casefold(), home, account["username"].strip().casefold()


def _promote_reconnect(cache, expected):
    staged = json.loads(cache.serialize())
    oid, home, address = expected
    candidates = list(staged.get("Account", {}).values())
    if len(candidates) != 1:
        return False
    account = candidates[0]
    if (account.get("home_account_id") != home or account.get("local_account_id", "").casefold() != oid
            or account.get("username", "").casefold() != address
            or account.get("environment") != "login.microsoftonline.com"):
        return False
    path = local_app_directory() / "msal_token_cache.bin"
    with CrossPlatLock(str(path) + ".lockfile"):
        if cached_account_binding() != expected:
            return False
        current = json.loads(FilePersistenceWithDataProtection(str(path)).load())
        for category, entries in staged.items():
            if isinstance(entries, dict):
                current.setdefault(category, {}).update(entries)
        temporary = path.with_name(f"reconnect-{token_hex(12)}.bin")
        try:
            FilePersistenceWithDataProtection(str(temporary)).save(json.dumps(current))
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
    return True


class SignInState(BaseModel):
    state: Literal["idle", "starting", "waiting", "complete", "failed"] = "idle"
    verification_url: str | None = None
    user_code: str | None = None


class LocalSignIn:
    def __init__(self, auth_factory=None, *, scopes=None):
        self._auth_factory = auth_factory
        self._scopes = list(MICROSOFT_SCOPES if scopes is None else scopes)
        self._lock = Lock()
        self._worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="emailops-signin")
        self._state = SignInState()
        self._flow: dict | None = None
        self._closed = False

    def snapshot(self) -> SignInState:
        with self._lock:
            return self._state

    def start(self) -> SignInState:
        with self._lock:
            if self._closed:
                raise RuntimeError("Sign-in is shutting down.")
            if self._state.state not in ("starting", "waiting"):
                self._state = SignInState(state="starting")
                self._worker.submit(self._sign_in)
            return self._state

    def _sign_in(self) -> None:
        success = False
        try:
            expected = None
            if self._auth_factory is None:
                expected = cached_account_binding()
                if expected is None:
                    return
                staged = msal.SerializableTokenCache()
                client = msal.PublicClientApplication(
                    os.environ["MICROSOFT_CLIENT_ID"], authority=os.environ["MICROSOFT_AUTHORITY"],
                    token_cache=staged, timeout=15,
                )
                scopes = self._scopes
            else:
                auth = self._auth_factory()
                client, scopes = auth.client, auth.scopes
            flow = client.initiate_device_flow(scopes=scopes)
            code, verification_url = flow.get("user_code"), flow.get("verification_uri")
            if not isinstance(code, str) or not re.fullmatch(r"[A-Za-z0-9-]{4,20}", code):
                return
            allowed = {
                "https://microsoft.com/devicelogin", "https://www.microsoft.com/devicelogin",
                "https://www.microsoft.com/link", "https://microsoft.com/link",
            }
            if not isinstance(verification_url, str) or verification_url not in allowed:
                return
            with self._lock:
                if self._closed:
                    return
                self._flow = flow
                self._state = SignInState(state="waiting", verification_url=verification_url, user_code=code)
            result = client.acquire_token_by_device_flow(flow)
            with self._lock:
                if not self._closed and "access_token" in result:
                    success = _promote_reconnect(staged, expected) if expected else True
        except Exception:
            pass
        finally:
            with self._lock:
                self._flow = None
                self._state = SignInState(state="complete" if success else "failed")

    def close(self) -> None:
        with self._lock:
            self._closed = True
            if self._flow is not None:
                self._flow["expires_at"] = 0
        self._worker.shutdown(cancel_futures=True)
