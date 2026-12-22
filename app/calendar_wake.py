"""Publish a calendar wake signal in the same transaction as a task change."""

from sqlalchemy import update

from app.models import CalendarSettings


def wake_calendar(session, user_id: int) -> None:
    session.execute(update(CalendarSettings).where(
        CalendarSettings.user_id == user_id, CalendarSettings.enabled.is_(True),
    ).values(change_version=CalendarSettings.change_version + 1))
