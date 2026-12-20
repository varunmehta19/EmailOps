"""Shared FastAPI database and connected-mailbox dependencies."""

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.local_account import AccountConflict
from app.models import User


def db_session(request: Request) -> Iterator[Session]:
    with request.app.state.sessions() as session:
        yield session


DatabaseSession = Annotated[Session, Depends(db_session)]


def lookup_account(session: Session, address: str) -> User | None:
    return session.scalar(select(User).where(User.ms_email == address))


def cached_address(request: Request) -> str:
    if address := getattr(request.state, "dashboard_account", None):
        return address
    try:
        address = request.app.state.account_reader()
    except AccountConflict:
        raise HTTPException(409, "The Outlook account could not be identified.") from None
    if address is None:
        raise HTTPException(401, "Connect an Outlook account first.")
    return address


def connected_account(request: Request, session: DatabaseSession) -> User:
    account = lookup_account(session, cached_address(request))
    if account is None:
        raise HTTPException(409, "The Outlook account has not synchronized yet.")
    return account


ConnectedAccount = Annotated[User, Depends(connected_account)]
