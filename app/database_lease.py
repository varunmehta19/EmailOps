"""Coordinate local processes with connection-owned MySQL locks."""

from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import SQLAlchemyError


class LeaseLost(RuntimeError):
    """The process no longer owns the work it was coordinating."""


@dataclass(frozen=True, slots=True)
class DatabaseLease:
    connection: Connection
    key: str
    acquired: bool

    def __bool__(self) -> bool:
        return self.acquired

    def require(self) -> None:
        if self.acquired:
            try:
                if self.connection.scalar(
                    text("SELECT IS_USED_LOCK(:key) = CONNECTION_ID()"), {"key": self.key},
                ):
                    return
            except SQLAlchemyError:
                if not self.connection.invalidated:
                    self.connection.invalidate()
        raise LeaseLost("Local mailbox coordination was lost.")


@contextmanager
def database_lease(engine: Engine, purpose: str):
    value = f"EmailOps:{engine.url.database}:{purpose}"
    key = "emailops:" + sha256(value.encode()).hexdigest()[:40]
    with engine.connect() as connection:
        acquired = connection.scalar(text("SELECT GET_LOCK(:key, 0)"), {"key": key}) == 1
        try:
            yield DatabaseLease(connection, key, acquired)
        finally:
            if acquired:
                try:
                    connection.scalar(text("SELECT RELEASE_LOCK(:key)"), {"key": key})
                except SQLAlchemyError:
                    if not connection.invalidated:
                        connection.invalidate()
