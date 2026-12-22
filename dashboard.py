"""Local Streamlit dashboard for EmailOps."""

from datetime import date, datetime, time
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo

import streamlit as st

from app.dashboard_cards import render_task_card
from app.dashboard_client import DashboardUnavailable, api_call, format_sync_time, sync_failure_message
from app.dashboard_filters import open_metric, render_count_and_sort, render_task_filters, view_params
from app.dashboard_panels import notification_badge, notification_panel, settings_panel
from app.dashboard_login import confirm_sign_out, login_page


_CSS = (Path(__file__).resolve().parent / "app" / "dashboard.css").read_text(encoding="utf-8")
_IST = ZoneInfo("Asia/Kolkata")
_PAGES = (
    ("Dashboard", "dashboard", ":material/dashboard:"),
    ("My Tasks", "pending", ":material/checklist:"),
    ("Needs Review", "review", ":material/rule:"),
    ("Completed", "completed", ":material/task_alt:"),
    ("Discarded", "discarded", ":material/inventory_2:"),
)
_METRICS = (
    ("pending", "Pending", "pending", None, None),
    ("due_today", "Due Today", "pending", "due_today", None),
    ("overdue", "Overdue", "pending", "overdue", None),
    ("potentially_overdue", "Potentially Overdue", "pending", "potentially_overdue", None),
    ("high_priority", "High Priority", "pending", None, "high"),
    ("needs_review", "Needs Review", "review", None, None),
)


def _load(path: str, **options) -> dict | None:
    try:
        return api_call(path, **options)
    except DashboardUnavailable:
        return None


@st.fragment
def _controls(account: dict | None, preferences: dict | None, pending_page):
    if st.session_state.pop("sign_out_requested", False):
        st.session_state["show_sign_out"] = True
        st.rerun()
    task_id = st.session_state.pop("selected_notification_task", None)
    if type(task_id) is int:
        st.session_state["notification_target"] = task_id
        open_metric(None, None)
        st.switch_page(pending_page)
    settings_changed = st.session_state.pop("settings_changed", False)
    notifications_changed = st.session_state.pop("notifications_changed", False)
    if settings_changed or notifications_changed:
        st.rerun()
    connected = bool(account and account["state"] == "connected")
    notifications = _load("/notifications") if connected else None
    with st.container(key="header_actions"):
        bell, settings = st.columns(2, vertical_alignment="center", gap="small")
        with bell:
            notification_panel(notifications, connected)
        with settings:
            settings_panel(account, preferences)


@st.fragment(run_every=2)
def _header(account: dict | None):
    if not _load("/auth/session"):
        st.rerun()
    now = datetime.now(_IST)
    today = now.date()
    next_deadline = st.session_state.get("next_visible_deadline")
    if next_deadline is not None and now > next_deadline:
        st.session_state.pop("next_visible_deadline", None)
        st.rerun()
    previous_day = st.session_state.get("dashboard_ist_date", today)
    st.session_state["dashboard_ist_date"] = today
    if today != previous_day:
        st.rerun()
    state = account.get("state") if account else None
    connected = state in ("connected", "awaiting_sync")
    sync = _load("/sync") if connected else None
    if sync and sync["state"] == "reauth_required":
        st.rerun()
    if sync is None and _load("/account") != account:
        st.rerun()
    active = bool(sync and sync["state"] == "running")
    if sync:
        marker = (account["email"], sync.get("job_id"), sync["state"], sync.get("last_synced_at"))
        previous = st.session_state.get("sync_marker")
        st.session_state["sync_marker"] = marker
        if previous and previous[0] == marker[0] and previous != marker and not active:
            st.rerun()
        if state == "connected" and _calendar_view_changed(account["email"], sync.get("calendar_revision")):
            if not st.session_state.get("rendering_dashboard"):
                st.rerun()

    notifications = _load("/notifications") if state == "connected" else None
    notification_badge(notifications.get("unread", 0) if notifications else 0)
    with st.container(key="header_sync"):
        synced, refresh = st.columns([5, 1], vertical_alignment="center", gap="small")
        if connected:
            text = format_sync_time(sync.get("last_synced_at")) if sync else "Sync status unavailable"
            synced.html(f'<div class="eo-sync-time">{escape(text)}</div>')
        with refresh:
            if st.button(
                "Sync now", icon=":material/refresh:", help="Sync now",
                key="sync_running" if active else "sync_now",
                disabled=not connected or active,
            ):
                try:
                    started = api_call("/sync", "POST")
                    st.session_state["sync_marker"] = (
                        account["email"], started["job_id"], started["state"], started.get("last_synced_at"),
                    )
                    st.rerun()
                except DashboardUnavailable:
                    st.session_state["sync_error"] = "Sync could not start."
    if error := st.session_state.pop("sync_error", None):
        _load_warning(error, key="email_sync_notice")
    if sync and (sync["state"] in ("failed", "partial") or sync.get("rate_limited")):
        st.caption(sync_failure_message(sync))
    elif sync and sync["state"] == "busy":
        st.caption("Email sync is already running.")


def _calendar_view_changed(address: str, revision: str | None) -> bool:
    marker = (address, revision)
    previous = st.session_state.get("calendar_view_marker", marker)
    popover = st.session_state.get("settings_popover_generation", 0)
    if (st.session_state.get(f"settings_popover_{popover}") or st.session_state.get("notifications_icon")
            or st.session_state.get("show_sign_out") or any("_edit_draft_" in key for key in st.session_state)):
        return False
    st.session_state["calendar_view_marker"] = marker
    return previous[0] == address and previous != marker


def _load_warning(message: str, *, key: str = "dashboard_load_notice") -> None:
    with st.container(key=key):
        st.warning(message)


@st.fragment(run_every=2)
def _sign_in(reconnect: bool = False):
    if st.button("Reconnect Outlook" if reconnect else "Connect Outlook",
                 disabled=st.session_state.get("signing_in", False), type="primary"):
        if _load("/account/sign-in", method="POST"):
            st.session_state["signing_in"] = True
            st.rerun()
        else:
            st.warning("Outlook sign-in could not start.")
    if not st.session_state.get("signing_in"):
        return
    status = _load("/account/sign-in")
    if status and status["state"] == "waiting":
        st.link_button("Open Microsoft sign-in", status["verification_url"])
        st.code(status["user_code"])
    elif status and status["state"] in ("complete", "failed"):
        st.session_state["signing_in"] = False
        if status["state"] == "complete":
            st.rerun()
        else:
            st.warning("Outlook sign-in did not complete.")


def _track_visible_deadline(tasks: list[dict]) -> None:
    now = datetime.now(_IST)
    times = []
    for task in tasks:
        if task.get("status") == "pending" and (clock := task.get("due_time")) and len(task["deadlines"]) == 1:
            stamp = datetime.combine(date.fromisoformat(task["deadlines"][0]), time.fromisoformat(clock), _IST)
            if stamp >= now:
                times.append(stamp)
    st.session_state["next_visible_deadline"] = min(times, default=None)


def _show_dashboard(summary: dict, pages: dict) -> None:
    _track_visible_deadline(summary["attention"])
    with st.container(key="dashboard_metrics"):
        columns = st.columns(6)
        for column, (key, label, target, deadline, priority) in zip(columns, _METRICS, strict=True):
            with column:
                if st.button(f"**{summary[key]}**\n\n{label}", key=f"metric_{key}", width="stretch"):
                    open_metric(deadline, priority)
                    st.switch_page(pages[target])
    with st.container(key="attention_heading"):
        st.subheader("Requires Attention", anchor=False)
    if not summary["attention"]:
        st.html('<div class="eo-empty-attention"><span class="eo-success">✓</span><strong>You\'re all caught up!</strong>'
                '<span>No tasks currently require your attention.</span></div>')
    for task in summary["attention"]:
        render_task_card(task, "attention")


def _page(title: str, view: str, account: dict | None, pages: dict) -> None:
    st.session_state.pop("next_visible_deadline", None)
    show_title = not account or account["state"] != "connected" or view in ("dashboard", "pending")
    if show_title:
        st.title(title, anchor=False)
    if account is None:
        _load_warning("The local EmailOps service is unavailable.")
        return
    if account["state"] == "conflict":
        st.warning("EmailOps could not identify a single Outlook account.")
        return
    if account["state"] in ("disconnected", "reauth_required"):
        if account["state"] == "reauth_required":
            st.warning("Outlook sign-in required.")
        _sign_in(reconnect=account["state"] == "reauth_required")
        return
    st.session_state.pop("signing_in", None)
    if account["state"] == "awaiting_sync":
        st.info("Sync Outlook to load your tasks.")
        return
    if view == "dashboard":
        summary = _load("/dashboard")
        if summary is None:
            _load_warning("The dashboard could not be loaded.")
        else:
            _show_dashboard(summary, pages)
        return
    if view == "pending":
        render_task_filters()
    tasks = _load("/tasks", params=view_params(view))
    if not show_title and (tasks is None or tasks["items"]):
        st.title(title, anchor=False)
    if tasks is None:
        _load_warning("The task list could not be loaded.")
        return
    _track_visible_deadline(tasks["items"])
    if view == "pending":
        render_count_and_sort(tasks["matched"], tasks["total"])
    if not tasks["items"]:
        st.caption("No tasks match your selections." if tasks["total"] else "No tasks here.")
    target = st.session_state.pop("notification_target", None) if view == "pending" else None
    if target is not None and not any(task["id"] == target for task in tasks["items"]):
        st.warning("This task is no longer available.")
    for task in tasks["items"]:
        render_task_card(task, view)
    if type(target) is int:
        st.html(f'''<script>
        const card = document.querySelector('.st-key-taskcard_pending_{target}');
        if (card) {{
          card.scrollIntoView({{block:'center'}});
          if (!matchMedia('(prefers-reduced-motion: reduce)').matches) {{
            card.animate([{{outline:'3px solid var(--eo-blue)'}},{{outline:'3px solid transparent'}}], 2400);
          }}
        }}
        </script>''', unsafe_allow_javascript=True)


def main() -> None:
    st.set_page_config(page_title="EmailOps", page_icon=":material/task_alt:", layout="wide")
    if not _load("/auth/session"):
        st.session_state.clear()
        st.html(f'<style>{_CSS}</style><span class="eo-system" hidden></span>')
        login_page()
        return
    if not st.session_state.get("dashboard_authenticated"):
        if not _load("/auth/activity", method="POST"):
            st.rerun()
        st.session_state["dashboard_authenticated"] = True
    account = _load("/account")
    settings = _load("/settings") if account and account["state"] == "connected" else None
    appearance = settings.get("appearance", "system") if settings else "system"
    if appearance not in ("system", "light", "dark"):
        appearance = "system"
    st.html(f'<style>{_CSS}</style><span class="eo-{appearance}" hidden></span>')
    pages = {}
    for title, view, icon in _PAGES:
        pages[view] = st.Page(
            lambda title=title, view=view: _page(title, view, account, pages),
            title=title, icon=icon, url_path=view, default=view == "dashboard",
        )
    current = st.navigation(list(pages.values()), position="sidebar")
    if st.session_state.get("dashboard_page") != current.url_path:
        if not _load("/auth/activity", method="POST"):
            st.rerun()
        for key in tuple(st.session_state):
            if "_expanded_" in key:
                del st.session_state[key]
        st.session_state["dashboard_page"] = current.url_path
    with st.container(key="app_header"):
        brand, sync, actions = st.columns([3, 3, 1], gap="small")
        brand.html('<div class="eo-wordmark">EmailOps</div>')
        with sync:
            st.session_state["rendering_dashboard"] = True
            try:
                _header(account)
            finally:
                st.session_state.pop("rendering_dashboard", None)
        with actions:
            _controls(account, settings, pages["pending"])
    current.run()
    if st.session_state.get("show_sign_out"):
        confirm_sign_out()


if __name__ == "__main__":
    main()
