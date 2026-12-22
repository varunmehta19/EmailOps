"""Scoped Graph transport for the signed-in user's primary calendar."""

from collections import defaultdict
import re
from urllib.parse import quote, urlsplit

import httpx

from app.auth import CALENDAR_SCOPE, MicrosoftAuth, OutlookReauthenticationRequired
from app.calendar_events import GRAPH_TIMEZONE
from app.graph_client import MicrosoftGraphClient


PROPERTY = "String {72fc94b8-afd5-4462-bd20-adf52e2cb607} Name EmailOpsAppointment"
_FIELDS = (
    "id,subject,body,start,end,isAllDay,showAs,isReminderOn,reminderMinutesBeforeStart,"
    "attendees,isOnlineMeeting,onlineMeeting,type,isOrganizer,isCancelled,recurrence"
)
_EXPAND = f"singleValueExtendedProperties($filter=id eq '{PROPERTY}')"
_PREFER = f'IdType="ImmutableId", outlook.timezone="{GRAPH_TIMEZONE}", outlook.body-content-type="html"'


class CalendarGraphError(RuntimeError):
    def __init__(self, status: int | None = None, delay: float = 0):
        super().__init__("The Outlook calendar request could not be completed.")
        self.status = status
        self.delay = delay


class UnsafeCalendarEvent(CalendarGraphError):
    """An item failed ownership or appointment safety checks."""


def _marker(event: dict) -> str | None:
    properties = event.get("singleValueExtendedProperties", [])
    if not isinstance(properties, list):
        return None
    matches = [item.get("value") for item in properties if isinstance(item, dict) and item.get("id") == PROPERTY]
    return matches[0] if len(matches) == 1 and isinstance(matches[0], str) else None


def _event_id(value: object) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_+=/-]{1,1024}", value):
        raise CalendarGraphError()
    return value


class CalendarGraph(MicrosoftGraphClient):
    def __init__(self, address: str, *, auth=None, client=None):
        try:
            super().__init__(auth if auth is not None else MicrosoftAuth(
                allow_interactive=False, expected_address=address, timeout=10, scopes=[CALENDAR_SCOPE],
            ))
        except (OSError, RuntimeError, ValueError, httpx.HTTPError):
            raise CalendarGraphError() from None
        self.client = client if client is not None else httpx.Client(timeout=10)
        self.collection = f"{self.base_url}/me/calendar/events"
        self._token = None

    def __enter__(self):
        return self

    def __exit__(self, *_error):
        self.client.close()

    def _access_token(self, *, refresh=False):
        try:
            if refresh:
                return self.auth.get_access_token(force_refresh=True)
            return self.auth.get_access_token()
        except OutlookReauthenticationRequired:
            raise
        except (OSError, RuntimeError, ValueError, httpx.HTTPError):
            raise CalendarGraphError() from None

    def _send(self, method, url, *, params=None, payload=None, etag=None, missing=False):
        self._validate_graph_url(url)
        if self._token is None:
            self._token = self._access_token()
        headers = {"Authorization": f"Bearer {self._token}", "Accept": "application/json", "Prefer": _PREFER}
        if etag is not None:
            headers["If-Match"] = etag
        try:
            response = self.client.request(method, url, params=params, json=payload, headers=headers)
            if response.status_code == 401:
                self._token = self._access_token(refresh=True)
                if method != "GET":
                    # Re-read task state and the event before retrying any mutation.
                    raise CalendarGraphError(409)
                headers["Authorization"] = f"Bearer {self._token}"
                response = self.client.request(method, url, params=params, headers=headers)
        except httpx.TransportError:
            raise CalendarGraphError() from None
        if response.status_code in {401, 403}:
            raise OutlookReauthenticationRequired("Calendar authorization is required.")
        if response.status_code == 404 and missing:
            try:
                code = response.json()["error"]["code"]
            except (ValueError, KeyError, TypeError):
                code = None
            if code in {"ErrorItemNotFound", "ResourceNotFound", "itemNotFound"}:
                return None
        if response.status_code not in {"GET": {200}, "POST": {201}, "PATCH": {200}, "DELETE": {204}}[method]:
            raise CalendarGraphError(response.status_code, self._get_retry_delay(response, 0))
        if method == "DELETE":
            return None
        try:
            data = response.json()
        except ValueError:
            raise CalendarGraphError() from None
        if not isinstance(data, dict):
            raise CalendarGraphError()
        return data

    def managed_events(self, prefix: str) -> dict[str, dict[str, dict]]:
        if not re.fullmatch(r"[0-9a-f]{32}:", prefix):
            raise ValueError("Invalid calendar namespace.")
        params = {
            "$filter": f"singleValueExtendedProperties/any(p:p/id eq '{PROPERTY}' and startswith(p/value,'{prefix}'))",
            "$expand": _EXPAND, "$select": _FIELDS, "$top": 100,
        }
        url = self.collection
        collection_path = urlsplit(url).path
        found = defaultdict(dict)
        seen = set()
        while url:
            if not isinstance(url, str) or url in seen or len(seen) == 100 or urlsplit(url).path != collection_path:
                raise CalendarGraphError()
            seen.add(url)
            page = self._send("GET", url, params=params)
            if not isinstance(page.get("value"), list):
                raise CalendarGraphError()
            for event in page["value"]:
                marker = _marker(event) if isinstance(event, dict) else None
                if not marker or not marker.startswith(prefix):
                    raise CalendarGraphError()
                found[marker][_event_id(event.get("id"))] = event
            url = page.get("@odata.nextLink")
            params = None
        return dict(found)

    def create(self, transaction_id: str, marker: str, appointment: dict) -> str:
        payload = appointment | {
            "isOnlineMeeting": False,
            "transactionId": transaction_id,
            "singleValueExtendedProperties": [{"id": PROPERTY, "value": marker}],
        }
        data = self._send("POST", self.collection, payload=payload)
        return _event_id(data.get("id"))

    def get(self, primary_id: str, marker: str) -> dict | None:
        url = f"{self.collection}/{quote(_event_id(primary_id), safe='')}"
        event = self._send("GET", url, params={"$select": _FIELDS, "$expand": _EXPAND}, missing=True)
        if event is not None and (event.get("id") != primary_id or _marker(event) != marker):
            raise UnsafeCalendarEvent()
        return event

    def _mutate(self, method: str, event: dict, marker: str, changes=None):
        if (_marker(event) != marker or event.get("attendees") != [] or event.get("isOrganizer") is not True
                or event.get("isOnlineMeeting") is not False or event.get("onlineMeeting") is not None
                or event.get("type") != "singleInstance" or event.get("recurrence") is not None
                or event.get("isCancelled") is not False):
            raise UnsafeCalendarEvent()
        etag = event.get("@odata.etag")
        if not isinstance(etag, str) or not re.fullmatch(r'(?:W/)?"[^"\r\n]+"', etag):
            raise UnsafeCalendarEvent()
        url = f"{self.collection}/{quote(_event_id(event.get('id')), safe='')}"
        self._send(method, url, payload=changes, etag=etag, missing=method == "DELETE")

    def update(self, event: dict, marker: str, changes: dict):
        self._mutate("PATCH", event, marker, changes)

    def delete(self, event: dict, marker: str):
        self._mutate("DELETE", event, marker)
