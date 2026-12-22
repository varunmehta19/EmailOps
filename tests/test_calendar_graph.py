"""Verify the Graph protocol boundary without calling Outlook."""

from unittest.mock import Mock
from uuid import uuid4

import httpx
import pytest

from app.auth import CALENDAR_SCOPE, MICROSOFT_SCOPES, MicrosoftAuth, OutlookReauthenticationRequired
from app.calendar_graph import CalendarGraph, CalendarGraphError, PROPERTY, UnsafeCalendarEvent


PREFIX = "0" * 32 + ":"
TRANSACTION = str(uuid4())
MARKER = PREFIX + TRANSACTION
PRIMARY = "https://graph.microsoft.com/v1.0/me/calendar/events"
EXTENSION = [{"id": PROPERTY, "value": MARKER}]


def appointment(**values):
    return {
        "id": "immutable-event", "@odata.etag": 'W/"event-version"',
        "singleValueExtendedProperties": EXTENSION, "attendees": [], "isOrganizer": True,
        "isOnlineMeeting": False, "type": "singleInstance", "isCancelled": False, **values,
    }


@pytest.fixture
def connect_graph(monkeypatch):
    monkeypatch.setenv("MICROSOFT_GRAPH_BASE_URL", "https://graph.microsoft.com/v1.0")

    def factory(handler, auth=None):
        auth = auth if auth is not None else Mock()
        auth.get_access_token.return_value = "synthetic-token"
        client = httpx.Client(transport=httpx.MockTransport(handler))
        return CalendarGraph("mailbox@example.invalid", auth=auth, client=client)

    return factory


def test_primary_calendar_scoped_listing_and_owned_patch_delete(connect_graph):
    calls = []

    def handler(request):
        import json

        calls.append(request)
        assert request.headers["authorization"] == "Bearer synthetic-token"
        assert 'IdType="ImmutableId"' in request.headers["prefer"]
        assert 'outlook.timezone="India Standard Time"' in request.headers["prefer"]
        if request.method == "GET":
            if request.url.path.endswith("/immutable-event"):
                return httpx.Response(200, json=appointment())
            if request.url.params.get("$skip") == "100":
                return httpx.Response(200, json={"value": []})
            assert request.url.path == "/v1.0/me/calendar/events"
            assert "startswith" in request.url.params["$filter"] and PREFIX in request.url.params["$filter"]
            assert PROPERTY in request.url.params["$expand"]
            return httpx.Response(200, json={"value": [appointment()], "@odata.nextLink": PRIMARY + "?$skip=100"})
        if request.method == "POST":
            body = json.loads(request.content)
            assert body["transactionId"] == TRANSACTION and body["singleValueExtendedProperties"] == EXTENSION
            assert body["isOnlineMeeting"] is False and "attendees" not in body and "categories" not in body
            return httpx.Response(201, json={"id": "immutable-event"})
        assert request.headers["if-match"] == 'W/"event-version"'
        assert request.url.path == "/v1.0/me/calendar/events/immutable-event"
        if request.method == "PATCH":
            assert json.loads(request.content) == {"showAs": "free"}
            return httpx.Response(200, json=appointment())
        return httpx.Response(204)

    with connect_graph(handler) as graph:
        assert set(graph.managed_events(PREFIX)[MARKER]) == {"immutable-event"}
        assert graph.create(TRANSACTION, MARKER, {"subject": "Task"}) == "immutable-event"
        event = graph.get("immutable-event", MARKER)
        graph.update(event, MARKER, {"showAs": "free"})
        graph.delete(event, MARKER)
    assert [call.method for call in calls] == ["GET", "GET", "POST", "GET", "PATCH", "DELETE"]


@pytest.mark.parametrize("fields", [
    {"singleValueExtendedProperties": []},
    {"attendees": [{"emailAddress": {"address": "other@example.invalid"}}]},
    {"isOrganizer": False}, {"isOnlineMeeting": True},
    {"type": "seriesMaster"}, {"isCancelled": True}, {"@odata.etag": None},
])
def test_refuses_unverified_or_unsafe_mutations_without_graph_requests(connect_graph, fields):
    handler = Mock(side_effect=AssertionError("A remote mutation must not be attempted"))
    with connect_graph(handler) as graph:
        for attempt in (
            lambda: graph.delete(appointment(**fields), MARKER),
            lambda: graph.update(appointment(**fields), MARKER, {"showAs": "free"}),
        ):
            with pytest.raises(UnsafeCalendarEvent):
                attempt()
    handler.assert_not_called()


@pytest.mark.parametrize("url", [
    "https://untrusted.example.invalid/v1.0/me/calendar/events",
    "https://graph.microsoft.com/v1.0/me/events",
])
def test_rejects_foreign_continuations(connect_graph, url):
    handler = Mock(return_value=httpx.Response(200, json={"value": [], "@odata.nextLink": url}))
    with connect_graph(handler) as graph:
        with pytest.raises((ValueError, CalendarGraphError)):
            graph.managed_events(PREFIX)
    handler.assert_called_once()


def test_not_found_requires_item_absence_and_rate_limit_preserves_retry_after(connect_graph):
    replies = [
        httpx.Response(404, json={"error": {"code": "ErrorItemNotFound"}}),
        httpx.Response(404, json={"error": {"code": "ErrorMailboxNotEnabledForRESTAPI"}}),
        httpx.Response(429, headers={"Retry-After": "1111"}, json={"error": {"message": "private"}}),
    ]
    with connect_graph(lambda request: replies.pop(0)) as graph:
        assert graph.get("immutable-event", MARKER) is None
        with pytest.raises(CalendarGraphError) as mailbox:
            graph.get("immutable-event", MARKER)
        assert mailbox.value.status == 404
        with pytest.raises(CalendarGraphError) as rate:
            graph.managed_events(PREFIX)
        assert rate.value.delay == 1111 and "private" not in str(rate.value)


def test_expired_token_renews_silently_and_revocation_is_actionable(connect_graph):
    reply = iter([httpx.Response(401), httpx.Response(200, json={"value": []}), httpx.Response(403)])
    auth = Mock()
    with connect_graph(lambda request: next(reply), auth) as graph:
        assert graph.managed_events(PREFIX) == {}
        auth.get_access_token.assert_called_with(force_refresh=True)
        with pytest.raises(OutlookReauthenticationRequired):
            graph.managed_events(PREFIX)


def test_auth_transport_failures_are_sanitized_and_retryable(connect_graph):
    handler = Mock()
    auth = Mock()
    auth.get_access_token.side_effect = OSError("private token endpoint details")
    with connect_graph(handler, auth) as graph:
        with pytest.raises(CalendarGraphError) as failure:
            graph.managed_events(PREFIX)
    assert failure.value.status is None
    assert "private" not in str(failure.value)
    handler.assert_not_called()


def test_calendar_auth_keeps_existing_mail_scope_and_never_prompts(monkeypatch, tmp_path):
    client = Mock()
    client.get_accounts.return_value = [{"username": "same@example.invalid"}]
    client.acquire_token_silent_with_error.return_value = {"error": "consent_required"}
    monkeypatch.setenv("MICROSOFT_CLIENT_ID", "synthetic-client")
    monkeypatch.setenv("MICROSOFT_AUTHORITY", "https://login.microsoftonline.com/consumers")
    monkeypatch.setattr("app.auth.local_app_directory", lambda: tmp_path)
    monkeypatch.setattr("app.auth.msal.PublicClientApplication", lambda **kwargs: client)
    existing = MicrosoftAuth()
    calendar = MicrosoftAuth(allow_interactive=False, expected_address="same@example.invalid", scopes=[CALENDAR_SCOPE])
    assert existing.scopes == MICROSOFT_SCOPES == ["Mail.Read", "User.Read"]
    with pytest.raises(OutlookReauthenticationRequired):
        calendar.get_access_token()
    client.acquire_token_silent_with_error.assert_called_once_with(
        scopes=["Calendars.ReadWrite"], account={"username": "same@example.invalid"},
    )
    client.initiate_device_flow.assert_not_called()
