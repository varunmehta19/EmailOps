"""Verify safe API-driven dashboard rendering without external providers."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from streamlit.testing.v1 import AppTest

import app.dashboard_client as client
import app.dashboard_cards as cards
import app.dashboard_panels as panels


_ENTRY = Path(__file__).resolve().parents[1] / "dashboard.py"


def test_sync_picker_native_default_and_saves(monkeypatch):
    settings = {}
    writes = []

    def fake(path, method="GET", *, json=None):
        if (path, method) == ("/settings", "GET"):
            return settings
        assert (path, method) == ("/settings", "PATCH")
        writes.append(json["auto_sync_minutes"])
        settings.update(json)

    monkeypatch.setattr(panels, "api_call", fake)
    script = """from app import dashboard_panels
dashboard_panels.settings_panel({'state': 'connected'}, dashboard_panels.api_call('/settings'))
"""
    dashboard = AppTest.from_string(script).run()
    picker = dashboard.selectbox[0]
    assert picker.value == 5
    assert picker.options[picker.proto.default] == "Every 5 minutes"
    picker.set_value(5).run()
    assert writes == []

    dashboard.selectbox[0].set_value(10).run()
    restarted = AppTest.from_string(script).run()
    picker = restarted.selectbox[0]
    assert picker.value == 10
    assert picker.options[picker.proto.default] == "Every 10 minutes"
    assert writes == [10]

    picker.set_value(0).run()
    picker = AppTest.from_string(script).run().selectbox[0]
    assert picker.value == 0
    assert picker.options[picker.proto.default] == "Off"
    assert writes == [10, None]


@pytest.mark.parametrize("title, view", [("Needs Review", "review"), ("Completed", "completed"), ("Discarded", "discarded")])
def test_secondary_page_title_requires_tasks(monkeypatch, title, view):
    import dashboard

    response = {"items": [], "total": 0}
    monkeypatch.setattr(dashboard, "_load", lambda *args, **kwargs: response)
    monkeypatch.setattr(dashboard, "render_task_card", Mock())
    script = f"from dashboard import _page\n_page({title!r}, {view!r}, {{'state': 'connected'}}, {{}})"
    result = AppTest.from_string(script).run()
    assert not result.title
    assert [caption.value for caption in result.caption] == ["No tasks here."]
    response.update(items=[{"id": 1}], total=1)
    result.run()
    assert [heading.value for heading in result.title] == [title]
    dashboard.render_task_card.assert_called_once_with({"id": 1}, view)


def test_sync_time_is_ist_twelve_hour_and_missing_time_is_honest():
    assert client.format_sync_time("2026-12-14T03:30:00Z") == "Last synced: 14/12/26, 9:00 AM IST"
    assert client.format_sync_time("2026-12-31T20:00:00Z") == "Last synced: 01/01/27, 1:30 AM IST"
    assert client.format_reminder_time("2026-12-14T13:30:00Z") == "7:00 PM IST"
    assert client.format_sync_time(None) == "Not synced yet"
    assert client.format_sync_time("2026-12-14T13:30:00") == "Sync time unavailable"


def test_only_confirmed_rate_limits_are_labelled_as_such():
    status = {"failed_stage": "extraction", "rate_limited": True, "retry_not_before": "2026-12-22T06:25:00Z"}
    assert client.sync_failure_message(status) == (
        "Gemini rate limit reached. Eligible emails are still queued for extraction. Retry eligible from 22 Dec, 11:55 AM IST."
    )
    status["rate_limited"] = False
    assert client.sync_failure_message(status).startswith("Sync did not finish during Gemini task extraction.")


def test_calendar_status_refresh_waits_while_settings_is_open(monkeypatch):
    import dashboard

    state = {"settings_popover_0": False}
    monkeypatch.setattr(dashboard, "st", SimpleNamespace(session_state=state))
    assert not dashboard._calendar_view_changed("example", "before")
    state["settings_popover_0"] = True
    assert not dashboard._calendar_view_changed("example", "recovered")
    state["settings_popover_0"] = False
    assert dashboard._calendar_view_changed("example", "recovered")
    assert not dashboard._calendar_view_changed("example", "recovered")


def test_dashboard_visibly_handles_unavailable_backend(monkeypatch):
    requests = []
    def unavailable(*args, **kwargs):
        requests.append(args[0])
        raise client.DashboardUnavailable("Safe synthetic error")

    monkeypatch.setattr(client, "api_call", unavailable)
    dashboard = AppTest.from_file(_ENTRY).run(timeout=15)
    assert not dashboard.exception
    assert not dashboard.title
    assert requests == ["/auth/session"]


def test_connected_shell_uses_actual_api_values(monkeypatch):
    def fake(path, **options):
        return {
            "/auth/session": {"authenticated": True},
            "/auth/activity": {"authenticated": True},
            "/account": {"state": "connected", "email": "dashboard@example.invalid"},
            "/sync": {"state": "idle", "last_synced_at": None},
            "/settings": {"appearance": "dark"},
            "/notifications": {"unread": 0, "items": []},
            "/dashboard": {
                "pending": 3, "due_today": 1, "overdue": 0, "potentially_overdue": 0,
                "high_priority": 2, "needs_review": 2, "attention": [],
            },
        }[path]

    monkeypatch.setattr(client, "api_call", fake)
    dashboard = AppTest.from_file(_ENTRY).run(timeout=15)
    assert not dashboard.exception
    assert dashboard.title[0].value == "Dashboard"
    assert dashboard.button(key="metric_pending").label == "**3**\n\nPending"
    assert dashboard.button(key="metric_needs_review").label == "**2**\n\nNeeds Review"
    assert dashboard.segmented_control(key="appearance_picker").value == "dark"


def test_dashboard_recovers_when_local_service_comes_online(monkeypatch):
    account_reads = 0

    def fake(path, **options):
        nonlocal account_reads
        if path in ("/auth/session", "/auth/activity"):
            return {"authenticated": True}
        assert path == "/account"
        account_reads += 1
        if account_reads == 1:
            raise client.DashboardUnavailable("Synthetic startup delay")
        return {"state": "disconnected", "email": None}

    monkeypatch.setattr(client, "api_call", fake)
    dashboard = AppTest.from_file(_ENTRY).run(timeout=15)
    assert not dashboard.exception
    assert any(button.label == "Connect Outlook" for button in dashboard.button)
    assert not dashboard.warning


def test_dashboard_attention_only_uses_the_backend_subset(monkeypatch):
    def fake(path, **options):
        return {
            "/auth/session": {"authenticated": True},
            "/auth/activity": {"authenticated": True},
            "/account": {"state": "connected", "email": "dashboard@example.invalid"},
            "/sync": {"state": "idle", "last_synced_at": None},
            "/settings": {"appearance": "light"},
            "/notifications": {"unread": 0, "items": []},
            "/dashboard": {
                "pending": 2, "due_today": 1, "overdue": 0, "potentially_overdue": 0,
                "high_priority": 1, "needs_review": 0, "attention": [
                    {"id": 9, "title": "Due action", "deadline_status": "due_today",
                     "priority": "high", "status": "pending", "needs_review": False},
                ],
            },
        }[path]

    monkeypatch.setattr(client, "api_call", fake)
    dashboard = AppTest.from_file(_ENTRY).run(timeout=15)
    assert not dashboard.exception
    assert sum(button.key.startswith("metric_") for button in dashboard.button) == 6
    assert dashboard.button(key="attention_done_9").label == "Done"
    assert dashboard.button(key="attention_details_9").label == "Show task details"

    dashboard.button(key="attention_details_9").click().run()
    assert dashboard.button(key="attention_details_9").label == "Hide task details"
    dashboard.run()
    assert dashboard.button(key="attention_details_9").label == "Hide task details"

    # Emulate arriving from a different Streamlit page in the same session.
    dashboard.session_state["dashboard_page"] = "pending"
    dashboard.session_state["pending_expanded_8"] = True
    dashboard.session_state["all_alerts"] = True
    dashboard.run()
    assert dashboard.button(key="attention_details_9").label == "Show task details"
    assert "pending_expanded_8" not in dashboard.session_state
    assert dashboard.session_state["all_alerts"]


def _filter_fixture():
    import streamlit as st
    from app.dashboard_filters import render_count_and_sort, render_task_filters, view_params

    render_task_filters()
    render_count_and_sort(1, 3)
    st.json(view_params("pending"))


def test_my_task_filter_controls_keep_search_and_sort_when_clearing():
    dashboard = AppTest.from_function(_filter_fixture).run(timeout=15)
    dashboard.text_input(key="task_filter_q").set_value("report").run()
    dashboard.pills(key="task_filter_deadline").set_value(["due_today", "upcoming"]).run()
    dashboard.pills(key="task_filter_priority").set_value(["normal", "high"]).run()
    dashboard.selectbox(key="task_filter_sort").set_value("priority").run()
    assert dashboard.session_state["task_list_preferences"] == {
        "q": "report", "deadline": ["due_today", "upcoming"], "priority": ["normal", "high"],
        "sort": "priority",
    }
    next(button for button in dashboard.button if button.label == "Clear all").click().run()
    assert dashboard.session_state["task_list_preferences"] == {
        "q": "report", "deadline": [], "priority": [], "sort": "priority",
    }
    assert any(caption.value == "Showing 1 of 3 tasks" for caption in dashboard.caption)


@pytest.mark.parametrize("action", ["review", "confirm", "done", "discard", "reopen", "restore"])
def test_transition_clears_only_affected_details_and_draft(monkeypatch, action):
    state = {"pending_expanded_7": True, "attention_edit_draft_7": {"title": "unsaved"},
             "pending_edit_draft_17": {"title": "other"}, "review_expanded_17": True}
    before = state.copy()
    api = Mock(side_effect=client.DashboardUnavailable("synthetic failure"))
    rerun = Mock()
    monkeypatch.setattr(cards, "st", SimpleNamespace(session_state=state, rerun=rerun, warning=Mock()))
    monkeypatch.setattr(cards, "api_call", api)
    cards._change(7, action)
    assert state == before
    rerun.assert_not_called()
    api.side_effect = None
    cards._change(7, action)
    assert state == {key: value for key, value in before.items() if key.endswith("_17")}
    api.assert_called_with(f"/tasks/7/{action}", "POST")
    rerun.assert_called_once()
