"""Revocable application sessions bound to one backend runtime."""

import hashlib
import json
import os
from pathlib import Path
import re
from secrets import token_hex, token_urlsafe

from msal_extensions import CrossPlatLock, FilePersistenceWithDataProtection

from app.local_account import cached_account_binding
from app.local_paths import local_app_directory


COOKIE = "emailops_workspace"
SESSION_HEADER = "X-EmailOps-Session"
IDLE_SECONDS = 24 * 60 * 60
ABSOLUTE_SECONDS = 7 * IDLE_SECONDS
_ID = re.compile(r"[A-Za-z0-9_-]{43}")


class DashboardSessions:
    def __init__(self, *, binding=cached_account_binding, clock, directory=None):
        self.binding = binding
        self.clock = clock
        self._runtime = token_urlsafe(32)
        path = Path(directory or local_app_directory()) / "dashboard_sessions.bin"
        path.parent.mkdir(parents=True, exist_ok=True)
        self._path = path
        self._store = FilePersistenceWithDataProtection(str(path))

    def _save(self, records):
        temporary = self._path.with_name(f"dashboard-sessions-{token_hex(12)}.bin")
        try:
            FilePersistenceWithDataProtection(str(temporary)).save(json.dumps(records))
            os.replace(temporary, self._path)
        finally:
            temporary.unlink(missing_ok=True)

    def _key(self, token):
        return hashlib.sha256(token.encode("ascii")).hexdigest() if token and _ID.fullmatch(token) else None

    def _read(self):
        return json.loads(self._store.load()) if self._path.exists() else {}

    def _current(self, record, now, binding):
        return bool(record.get("runtime") == self._runtime and binding and
                    tuple(record["binding"]) == binding and
                    0 <= now - record["created"] < ABSOLUTE_SECONDS and
                    0 <= now - record["last_used"] < IDLE_SECONDS)

    def issue(self, binding):
        if not binding or binding != self.binding():
            raise ValueError("The authorized workspace identity changed.")
        token = token_urlsafe(32)
        with CrossPlatLock(str(self._path) + ".lock"):
            now = self.clock().timestamp()
            records = {key: row for key, row in self._read().items() if self._current(row, now, binding)}
            records[self._key(token)] = {
                "binding": binding, "runtime": self._runtime, "created": now, "last_used": now,
            }
            self._save(records)
        return token

    def validate(self, token, *, activity=False):
        if (key := self._key(token)) is None:
            return None
        with CrossPlatLock(str(self._path) + ".lock"):
            now = self.clock().timestamp()
            records = self._read()
            row = records.get(key)
            binding = self.binding()
            if row is None or not self._current(row, now, binding):
                return None
            if activity:
                row["last_used"] = now
                self._save(records)
            return binding

    def revoke(self, token):
        if (key := self._key(token)) is None:
            return
        with CrossPlatLock(str(self._path) + ".lock"):
            records = self._read()
            if records.pop(key, None) is not None:
                self._save(records)
