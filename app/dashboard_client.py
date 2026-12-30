
"""Server-side API client for the local Streamlit dashboard."""

import ssl
from datetime import datetime, time
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

import certifi
import httpx
import streamlit as st

from app.dashboard_sessions import COOKIE, SESSION_HEADER
from app.local_api_security import API_HOST, API_PORT, API_TOKEN_HEADER, local_api_token


API_URL = f"http://{API_HOST}:{API_PORT}"


@lru_cache(maxsize=1)
def _local_ssl_context() -> ssl.SSLContext:
    """Reuse a verified SSL context to avoid repeated certificate loading."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_verify_locations(
        cadata=Path(certifi.where()).read_text(encoding="ascii")
    )
    return context


class DashboardUnavailable(RuntimeError):
    """A safe message suitable for the local dashboard."""


def api_call(path: str, method: str = "GET", **options) -> dict:
    if not path.startswith("/") or path.startswith("//"):
        raise ValueError("Expected a local API path.")
    try:
        token = local_api_token()
        headers = {API_TOKEN_HEADER: token}
        if session := st.context.cookies.get(COOKIE):
            headers[SESSION_HEADER] = session
        with httpx.Client(
            base_url=API_URL,
            trust_env=False,
            timeout=5,
            verify=_local_ssl_context(),
        ) as client:
            reply = client.request(method, path, headers=headers, **options)
            reply.raise_for_status()
            payload = reply.json()
    except (httpx.HTTPError, OSError, RuntimeError, ValueError):
        raise DashboardUnavailable("The local EmailOps service is unavailable.") from None
    if not isinstance(payload, dict):
        raise DashboardUnavailable("The local EmailOps service returned an invalid response.")
    return payload


def _ist_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        stamp = datetime.fromisoformat(value)
        if stamp.utcoffset() is None:
            return None
        return stamp.astimezone(ZoneInfo("Asia/Kolkata"))
    except (ValueError, TypeError):
        return None


def format_sync_time(value: str | None) -> str:
    if not value:
        return "Not synced yet"
    if (local := _ist_timestamp(value)) is None:
        return "Sync time unavailable"
    return f"Last synced: {local:%d/%m/%y}, {local.strftime('%I:%M %p').lstrip('0')} IST"


def format_reminder_time(value: str | None) -> str:
    if (local := _ist_timestamp(value)) is None:
        return ""
    return f"{local.strftime('%I:%M %p').lstrip('0')} IST"


def format_deadline_time(value: str | None) -> str:
    if not value:
        return ""
    deadline = time.fromisoformat(value)
    pattern = "%I:%M:%S %p" if deadline.second else "%I:%M %p"
    return deadline.strftime(pattern).lstrip("0")


def sync_failure_message(status: dict) -> str:
    stages = {
        "outlook": "Outlook message retrieval",
        "preprocessing": "email preparation",
        "extraction": "Gemini task extraction",
        "persistence": "saving extracted tasks",
        "reminders": "updating reminders",
        "coordination": "starting or coordinating sync",
    }
    stage = stages.get(status.get("failed_stage"))
    if status.get("rate_limited"):
        message = "Gemini rate limit reached. Eligible emails are still queued for extraction."
    else:
        message = f"Sync did not finish during {stage}." if stage else "The last sync did not finish all work."
    if retry := status.get("retry_not_before"):
        local = datetime.fromisoformat(retry).astimezone(ZoneInfo("Asia/Kolkata"))
        time = local.strftime("%I:%M %p").lstrip("0")
        message += f" Retry eligible from {local.day} {local:%b}, {time} IST."
    return message
