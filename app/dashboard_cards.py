"""Render task cards, details, and account-scoped task actions."""

from datetime import date, datetime
from html import escape
from zoneinfo import ZoneInfo

import streamlit as st

from app.dashboard_client import DashboardUnavailable, api_call, format_deadline_time


_DATE_LABELS = {
    "overdue": "Overdue", "potentially_overdue": "Potentially Overdue", "due_today": "Due Today",
    "upcoming": "Upcoming", "no_deadline": "No Deadline",
}
_PRIORITIES = ("automatic", "high", "normal", "low")
_STATUSES = {"pending": "Pending", "done": "Completed", "dismissed": "Discarded"}
_IST = ZoneInfo("Asia/Kolkata")


def _date_label(day: date) -> str:
    return f"{day.day} {day:%B %Y}"


def deadline_text(task: dict) -> str:
    if dates := task.get("deadlines"):
        day = " or ".join(_date_label(date.fromisoformat(value)) for value in dates)
        clock = format_deadline_time(task.get("due_time"))
        return f"{day} · {clock}" if clock else day
    return "Deadline unclear" if task.get("deadline_unclear") else "Not specified"


def _receipt(value: str | None) -> str:
    if not value:
        return ""
    return _date_label(datetime.fromisoformat(value).astimezone(_IST).date())


def _change(key: int, action: str) -> None:
    try:
        api_call(f"/tasks/{key}/{action}", "POST")
        for state in list(st.session_state):
            if state.endswith((f"_expanded_{key}", f"_edit_draft_{key}")):
                st.session_state.pop(state, None)
        st.rerun()
    except DashboardUnavailable:
        st.warning("The task could not be updated.")


@st.dialog("Are you sure you want to discard this task?")
def _discard(key: int) -> None:
    cancelled, confirmed = confirmation_buttons("Discard", "discard_dialog")
    if cancelled:
        st.rerun()
    if confirmed:
        _change(key, "discard")


def confirmation_buttons(label: str, key: str) -> tuple[bool, bool]:
    """Use the task discard dialog layout for destructive confirmations."""
    cancel, confirm = st.columns(2)
    return (
        cancel.button("Cancel", key=f"{key}_cancel", width="stretch"),
        confirm.button(label, key=f"{key}_confirm", width="stretch", type="primary"),
    )


def _start_edit(key: int, state: str) -> None:
    try:
        st.session_state[state] = api_call(f"/tasks/{key}")
    except DashboardUnavailable:
        st.warning("The task could not be loaded.")
        return
    st.rerun()


def _edit(task: dict, state: str) -> None:
    key = task["id"]
    original_days = task["deadlines"]
    original_priority = task["priority"] if task["priority_locked"] else "automatic"
    original_notes = task["notes"] or ""
    original_time = task.get("due_time") or ""
    with st.form(f"{state}_form", enter_to_submit=False):
        title = st.text_input("Task title", value=task["title"], max_chars=255)
        notes = st.text_area("Notes", value=original_notes, max_chars=10000)
        deadline = st.date_input("Deadline", value=date.fromisoformat(original_days[0]) if original_days else None)
        clock = st.text_input("Deadline time (IST)", value=original_time, placeholder="HH:MM", max_chars=8)
        priority = st.selectbox("Priority", _PRIORITIES, index=_PRIORITIES.index(original_priority), format_func=str.title)
        save, cancel = st.columns(2)
        submitted = save.form_submit_button("Save Changes", type="primary")
        cancelled = cancel.form_submit_button("Cancel")
    if cancelled:
        del st.session_state[state]
        st.rerun()
    if not submitted:
        return
    if not title.strip():
        st.warning("Enter a task title.")
        return
    clock = clock.strip()
    if clock and deadline is None and clock != original_time:
        st.warning("Choose a deadline date for this time.")
        return
    patch = {}
    if title.strip() != task["title"]:
        patch["title"] = title.strip()
    if notes.strip() != original_notes:
        patch["notes"] = notes.strip() or None
    if (deadline.isoformat() if deadline else None) != (original_days[0] if original_days else None):
        patch["deadlines"] = [deadline.isoformat()] if deadline else []
    if deadline is not None and clock != original_time:
        patch["due_time"] = clock or None
    if priority != original_priority:
        patch["priority"] = priority
    try:
        if patch:
            api_call(f"/tasks/{key}", "PATCH", json=patch)
        del st.session_state[state]
        st.rerun()
    except DashboardUnavailable:
        st.warning("The changes could not be saved.")


def _details(key: int) -> None:
    try:
        task = api_call(f"/tasks/{key}")
    except DashboardUnavailable:
        st.warning("The task details could not be loaded.")
        return
    state = "Needs Review" if task["needs_review"] and task["status"] == "pending" else _STATUSES[task["status"]]
    st.text(f"Owner · {task['owner'] or 'Unconfirmed'}")
    st.text(f"Status · {state}")
    if notes := task.get("notes"):
        st.text("Notes")
        st.text(notes)
    if task["needs_review"] and task["status"] == "pending":
        with st.container(border=True):
            st.markdown("**Why review is needed**")
            for reason in task["review_reasons"]:
                if "ownership" in reason.casefold() or "who owns" in reason.casefold():
                    reason = "It is unclear whether this task is assigned to you."
                elif "depends on a condition" in reason.casefold():
                    reason = "This task depends on a condition that has not been confirmed."
                st.text(reason)
    elif task["status"] == "pending" and st.button("Move to Review", key=f"review_{key}", type="tertiary"):
        _change(key, "review")


def _actions(task: dict, scope: str, edit_state: str) -> None:
    key = task["id"]
    status = task["status"]
    if status == "pending":
        primary, edit, source, _, discard = st.columns([2.0, 1, 1, 3.5, 1.35])
        review = task["needs_review"]
        if primary.button(
            "This is my task" if review else "Done", type="primary",
            key=f"{scope}_{'confirm' if review else 'done'}_{key}",
        ):
            _change(key, "confirm" if review else "done")
        if edit.button("Edit", key=f"{scope}_edit_{key}"):
            _start_edit(key, edit_state)
        if discard.button("Discard", key=f"{scope}_discard_{key}"):
            _discard(key)
    else:
        primary, source, _ = st.columns([1.2, 1.2, 6])
        action = "reopen" if status == "done" else "restore"
        if primary.button(action.title(), key=f"{scope}_{action}_{key}"):
            _change(key, action)
    if link := task.get("outlook_link"):
        source.link_button("Outlook", link, help="Open the original email in Outlook")
    else:
        source.button("Outlook", disabled=True, key=f"{scope}_no_source_{key}", help="Source link unavailable")


def render_task_card(task: dict, scope: str) -> None:
    key = task["id"]
    with st.container(key=f"taskcard_{scope}_{key}", border=True):
        priority = task["priority"] if task["priority"] in _PRIORITIES[1:] else "normal"
        active = task["status"] == "pending"
        if active:
            indicator = f'<span class="eo-priority eo-{priority}"><span aria-hidden="true">⚑</span> {priority.title()}</span>'
        elif task["status"] == "done":
            indicator = '<span class="eo-priority eo-success">✓ Completed</span>'
        else:
            indicator = '<span class="eo-priority">▣ Discarded</span>'
        st.html(f'<div class="eo-task-title"><h3>{escape(task["title"])}</h3>{indicator}</div>')
        status = task.get("deadline_status")
        badge = (
            f'<span class="eo-date-badge eo-{status}">{_DATE_LABELS[status]}</span>'
            if active and status in _DATE_LABELS and status != "no_deadline" else ""
        )
        st.html(
            f'<div class="eo-row"><span aria-hidden="true" class="eo-row-icon">calendar_today</span>'
            f'<span>{"" if active else "Deadline: "}{escape(deadline_text(task))}</span>{badge}</div>'
        )
        if calendar_state := {
            "pending": "Calendar Sync Pending", "syncing": "Syncing to Calendar",
            "synced": "Synced to Calendar", "unsuccessful": "Calendar Sync Failed",
        }.get(task.get("calendar_state")):
            st.caption(calendar_state)
        subject, toggle = st.columns([5, 2], vertical_alignment="center")
        source_title = task.get("subject") or "Subject unavailable"
        subject.html(
            '<div class="eo-row"><span aria-hidden="true" class="eo-row-icon">mail</span>'
            f'<span>{escape(source_title)}</span></div>'
        )
        toggle_state = f"{scope}_expanded_{key}"
        expanded = st.session_state.get(toggle_state, False)
        if toggle.button(
            "Hide task details" if expanded else "Show task details",
            icon=":material/expand_less:" if expanded else ":material/expand_more:",
            key=f"{scope}_details_{key}", width="stretch",
        ):
            expanded = not expanded
            st.session_state[toggle_state] = expanded
            st.rerun()
        received = _receipt(task.get("received_at"))
        source_meta = " · ".join(filter(None, (
            task.get("sender_name"), f"Received on {received}" if received else "",
        )))
        if source_meta:
            st.text(source_meta)
        if task["status"] == "done" and (completed := _receipt(task.get("completed_at"))):
            st.caption(f"Completed {completed}")
        if expanded:
            _details(key)
        edit_state = f"{scope}_edit_draft_{key}"
        if task["status"] != "pending":
            st.session_state.pop(edit_state, None)
        if draft := st.session_state.get(edit_state):
            _edit(draft, edit_state)
        else:
            _actions(task, scope, edit_state)
