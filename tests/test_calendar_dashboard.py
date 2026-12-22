"""Verify that disabling calendar sync needs an explicit follow-up action."""

from streamlit.testing.v1 import AppTest

from app import dashboard_panels


def test_calendar_toggle_requires_confirmation(monkeypatch):
    requests = []
    status = {"enabled": True, "connection": "connected", "cleanup": "none"}

    def api(path, method="GET", *, json=None):
        assert path == "/calendar"
        if method == "PATCH":
            requests.append(json)
            status["enabled"] = json["enabled"]
            status["cleanup"] = "none" if json["enabled"] else "pending"
        return status

    monkeypatch.setattr(dashboard_panels, "api_call", api)
    app = AppTest.from_string("from app.dashboard_panels import _calendar_settings\n_calendar_settings()").run()
    app.toggle(key="calendar_sync_picker").set_value(False).run()
    assert requests == [] and app.toggle(key="calendar_sync_picker").value is True
    assert [button.label for button in app.button] == ["Cancel", "Turn Off and Remove Events"]
    app.button(key="calendar_disable_cancel").click().run()
    assert requests == [] and app.toggle(key="calendar_sync_picker").value is True
    app.toggle(key="calendar_sync_picker").set_value(False).run()
    app.button(key="calendar_disable_confirm").click().run()
    assert requests == [{"enabled": False, "confirm_removal": True}]
    assert any(caption.value == "Calendar event removal is pending." for caption in app.caption)
    app.toggle(key="calendar_sync_picker").set_value(True).run()
    assert requests[-1] == {"enabled": True}
    assert not app.exception


def test_notifications_show_the_deadline_without_the_generation_stamp():
    script = """
from app.dashboard_panels import notification_panel
notification_panel({"batch":"2026-12-22", "unread":2, "items":[
    {"id":1,"task_id":10,"task_title":"Date only","label":"Due Today","deadline":"2026-12-22",
       "remind_at":"2026-12-22T04:11:00Z","read":False},
    {"id":2,"task_id":11,"task_title":"Timed","label":"Due Today","deadline":"2026-12-22",
       "due_time":"17:00:00","remind_at":"2026-12-22T04:11:00Z","read":False},
]}, True)
"""
    app = AppTest.from_string(script).run()
    for key, suffix in (("open_alert_1", "22 December 2026"), ("open_alert_2", "22 December 2026 · 5:00 PM")):
        label = app.button(key=key).label
        assert label.endswith(suffix) and "9:41" not in label and "IST" not in label
