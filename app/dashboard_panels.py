"""Same-page settings and notification controls."""

from datetime import date
from html import escape
import re
import streamlit as st

from app.dashboard_cards import confirmation_buttons
from app.dashboard_client import DashboardUnavailable, api_call, format_deadline_time, format_sync_time


_BELL = "notifications_icon"
_GEAR = "settings_icon"
_SYNC_OPTIONS = (0, 5, 10, 15, 30, 60)


def _panel_title(title: str, key: str, *, popover_key: str | None = None):
    heading, close = st.columns([6, 1], vertical_alignment="center")
    heading.markdown(f"**{title}**")
    close.button("×", key=f"close_{key}", help=f"Close {title.lower()}", type="tertiary",
                 on_click=st.session_state.__setitem__, args=(popover_key or key, False))


def _save_setting(field: str, widget: str):
    value = st.session_state[widget]
    if field == "appearance" and value is None:
        return
    if field == "auto_sync_minutes" and value == 0:
        value = None
    try:
        api_call("/settings", "PATCH", json={field: value})
        st.session_state["settings_changed"] = True
    except DashboardUnavailable:
        st.session_state["settings_error"] = "The setting could not be saved."


def _request_sign_out() -> None:
    # Remount the native popover closed before the separate dialog renders.
    st.session_state["settings_popover_generation"] = st.session_state.get("settings_popover_generation", 0) + 1
    st.session_state["sign_out_requested"] = True
    st.session_state.pop("calendar_disable_requested", None)


def _sign_out_footer() -> None:
    st.divider()
    st.button("Sign out", icon=":material/logout:", type="tertiary", width="stretch", key="sign_out",
              on_click=_request_sign_out)


def _save_calendar(enabled: bool) -> bool:
    payload = {"enabled": enabled}
    if not enabled:
        payload["confirm_removal"] = True
    try:
        api_call("/calendar", "PATCH", json=payload)
        return True
    except DashboardUnavailable:
        st.session_state["settings_error"] = "Calendar sync could not be updated."
        return False


def _change_calendar(widget: str) -> None:
    if st.session_state[widget]:
        if not _save_calendar(True):
            st.session_state[widget] = False
    else:
        st.session_state[widget] = True
        st.session_state["calendar_disable_requested"] = True


def _confirm_calendar_disable() -> None:
    with st.container(key="calendar_disable_confirmation", border=True):
        st.markdown("**Turn off calendar sync?**")
        cancelled, confirmed = confirmation_buttons("Turn Off and Remove Events", "calendar_disable")
    if cancelled or (confirmed and _save_calendar(False)):
        st.session_state.pop("calendar_disable_requested", None)
        st.rerun()


@st.fragment(run_every=2)
def _calendar_authorization():
    try:
        status = api_call("/calendar/authorize")
    except DashboardUnavailable:
        st.caption("Microsoft authorization is unavailable.")
        return
    if status["state"] == "waiting":
        st.link_button("Open Microsoft sign-in", status["verification_url"])
        st.code(status["user_code"])
    elif status["state"] in {"complete", "failed", "idle"}:
        st.session_state.pop("calendar_authorizing", None)
        st.session_state["calendar_auth_result"] = status["state"]
        st.rerun()


def _calendar_settings() -> None:
    try:
        calendar = api_call("/calendar")
    except DashboardUnavailable:
        st.caption("Outlook Calendar is unavailable.")
        return
    enabled = calendar["enabled"]
    widget = "calendar_sync_picker"
    if st.session_state.get(widget) != enabled:
        st.session_state[widget] = enabled
    label, control = st.columns([7, 1.4], gap="small", vertical_alignment="center")
    label.markdown("**Calendar Sync**")
    control.toggle("Calendar Sync", label_visibility="collapsed",
                   key=widget, on_change=_change_calendar, args=(widget,))
    if message := {
        "authorization_required": "Calendar authorization required",
        "unavailable": "Calendar unavailable",
    }.get(calendar["connection"]):
        label.caption(message)
    _sync_stamp(calendar)
    if enabled and st.session_state.get("calendar_disable_requested"):
        _confirm_calendar_disable()
    cleanup = calendar["cleanup"]
    if cleanup != "none":
        st.caption("Calendar event removal is pending." if cleanup == "pending"
                   else "Some EmailOps calendar events could not yet be removed.")
    result = st.session_state.pop("calendar_auth_result", None)
    if result == "complete":
        st.caption("Microsoft authorization completed. Calendar status updates after the next sync.")
    elif result == "failed":
        st.caption("Microsoft did not authorize Calendar access.")
    if st.session_state.get("calendar_authorizing"):
        _calendar_authorization()
    elif calendar["connection"] == "authorization_required" and st.button("Authorize Calendar", key="authorize_calendar"):
        try:
            api_call("/calendar/authorize", "POST")
            st.session_state["calendar_authorizing"] = True
            st.rerun()
        except DashboardUnavailable:
            st.caption("Microsoft authorization could not start.")


def _sync_stamp(status: dict) -> None:
    st.html(f'<div class="eo-sync-time eo-settings-sync-time">{escape(format_sync_time(status.get("last_synced_at")))}</div>')


def settings_panel(account: dict | None, settings: dict | None):
    generation = st.session_state.get("settings_popover_generation", 0)
    popover_key = f"settings_popover_{generation}"
    with st.container(key=_GEAR), st.popover(
        "Settings", icon=":material/settings:", key=popover_key, on_change="rerun",
    ) as popover:
        if not popover.open:
            st.session_state.pop("calendar_disable_requested", None)
        _panel_title("Settings", _GEAR, popover_key=popover_key)
        if account and account.get("email"):
            with st.container(border=True, key="connected_account"):
                icon, details = st.columns([1, 8], gap="small", vertical_alignment="center")
                icon.markdown(":material/account_circle:")
                with details:
                    st.text(account["email"])
                    if account["state"] in {"connected", "awaiting_sync"}:
                        st.markdown('<span class="eo-account-dot" aria-hidden="true"></span> Outlook Connected',
                                    unsafe_allow_html=True)
                    elif account["state"] == "reauth_required":
                        st.caption("Outlook sign-in required")
        if settings is None:
            st.caption("Settings are unavailable.")
            _sign_out_footer()
            return
        fields = {
            "deadline_reminders_enabled": ("deadline_reminders_picker", settings.get("deadline_reminders_enabled", True)),
            "overdue_reminders_enabled": ("overdue_reminders_picker", settings.get("overdue_reminders_enabled", True)),
            "appearance": ("appearance_picker", settings.get("appearance", "system")),
        }
        for field, (widget, value) in fields.items():
            if field.endswith("_reminders_enabled") and widget not in st.session_state:
                # Its first rendered value comes from the stored preference,
                # not the native toggle's default Off.
                continue
            if st.session_state.get(widget) != value:
                st.session_state[widget] = value
        # Initialize the widget from the persisted value, including on a fresh mount.
        # A different persisted interval remounts the picker with that value.
        sync_minutes = settings.get("auto_sync_minutes", 5) or 0
        sync_widget = f"auto_sync_picker_{sync_minutes}"
        st.markdown("**Email Sync**")
        st.caption("Automatically checks Outlook for new emails.")
        st.selectbox(
            "Email Sync interval", _SYNC_OPTIONS,
            index=_SYNC_OPTIONS.index(sync_minutes),
            format_func=lambda value: f"Every {value} minutes" if value else "Off",
            key=sync_widget, on_change=_save_setting, args=("auto_sync_minutes", sync_widget),
            label_visibility="collapsed",
        )
        st.divider()
        st.markdown("**Reminders**")
        for title, description, field in (
            ("Deadline reminders", "Notifications for upcoming deadlines.", "deadline_reminders_enabled"),
            ("Overdue reminders", "Notifications for overdue tasks.", "overdue_reminders_enabled"),
        ):
            with st.container(key=f"reminder_row_{field}"):
                label, control = st.columns([7, 1.4], gap="small", vertical_alignment="center")
                label.markdown(title)
                label.caption(description)
                widget, enabled = fields[field]
                control.toggle(title, value=enabled, label_visibility="collapsed", key=widget, on_change=_save_setting,
                               args=(field, widget))
        if popover.open:
            st.divider()
            _calendar_settings()
        st.divider()
        st.markdown("**Appearance**")
        st.segmented_control(
            "Appearance", ("light", "dark", "system"), label_visibility="collapsed",
            format_func={"light": ":material/light_mode: Light", "dark": ":material/dark_mode: Dark",
                         "system": ":material/desktop_windows: System"}.__getitem__,
            key="appearance_picker", on_change=_save_setting, args=("appearance", "appearance_picker"),
        )
        if error := st.session_state.pop("settings_error", None):
            st.warning(error)
        _sign_out_footer()


def _read_notification(path: str, batch: str | None = None) -> None:
    st.session_state[_BELL] = True
    try:
        options = {"json": {"batch": batch}} if batch else {}
        api_call(path, "POST", **options)
        st.session_state["notifications_changed"] = True
    except DashboardUnavailable:
        st.session_state["notifications_error"] = "The notifications could not be updated."


def _open_notification(notification_id: int, task_id: int) -> None:
    try:
        api_call(f"/notifications/{notification_id}/read", "POST")
    except DashboardUnavailable:
        st.session_state["notifications_error"] = "This task is no longer available."
        return
    st.session_state[_BELL] = False
    st.session_state["selected_notification_task"] = task_id


def notification_badge(unread: int) -> None:
    content = "none"
    if isinstance(unread, int) and unread > 0:
        badge = str(unread) if unread < 100 else "99+"
        content = f'"{badge}"'
    st.html(f'<style>.st-key-notifications_icon button::after {{ content: {content}; }}</style>')


def notification_panel(notifications: dict | None, enabled: bool):
    unread = notifications.get("unread", 0) if notifications else 0
    with st.popover(
        "Notifications", icon=":material/notifications:", key=_BELL, disabled=not enabled,
        help=f"{unread} unread" if unread else "Notifications",
        on_change="rerun",
    ):
        if not enabled:
            return
        _panel_title("Notifications", _BELL)
        if error := st.session_state.pop("notifications_error", None):
            st.warning(error)
        if notifications is None:
            st.caption("Notifications are unavailable.")
            return
        items = notifications.get("items", [])
        batch = notifications.get("batch")
        if st.session_state.get("alerts_batch") != batch:
            st.session_state["alerts_batch"] = batch
            st.session_state["all_alerts"] = False
        if not items:
            st.divider()
            st.markdown(":material/notifications_none: **No notifications**")
            st.caption("You're all caught up!")
            return
        header, action = st.columns([1, 1], vertical_alignment="center", gap="small")
        header.caption(f"{unread} unread notification{'s' if unread != 1 else ''}")
        if unread:
            action.button("Mark all as read", key="mark_all_notifications", type="tertiary", width="stretch",
                          on_click=_read_notification,
                          args=("/notifications/read-all", batch))
        expanded = st.session_state.get("all_alerts", False)
        with st.container(height=320 if expanded and len(items) > 3 else "content"):
            for item in (items if expanded else items[:3]):
                due = date.fromisoformat(item["deadline"]) if item.get("deadline") else None
                details = " · ".join(filter(None, (
                    item["label"], f"{due.day} {due:%B %Y}" if due else None,
                    format_deadline_time(item.get("due_time")),
                )))
                title = re.sub(r"([\\`*_\[\]()!<>])", r"\\\1", " ".join(item["task_title"].splitlines()))
                kind = "read" if item["read"] else "unread"
                with st.container(key=f"alert_{kind}_{item['id']}"):
                    st.button(f"**{title}**\n\n{details}", icon=":material/event_upcoming:",
                                key=f"open_alert_{item['id']}", type="tertiary", width="stretch",
                                on_click=_open_notification, args=(item["id"], item["task_id"]))
                    if not item["read"]:
                        st.button("Mark as read", type="tertiary", key=f"read_alert_{item['id']}",
                                      on_click=_read_notification, args=(f"/notifications/{item['id']}/read",))
        if len(items) > 3 and st.button("Show latest alerts" if expanded else "View all alerts", type="tertiary"):
            st.session_state["all_alerts"] = not expanded
            st.rerun()
        _, clear = st.columns([3, 2], gap="small")
        clear.button("Clear all", type="tertiary", width="stretch", key="clear_notifications_trigger",
                     on_click=_read_notification, args=("/notifications/clear", batch))
