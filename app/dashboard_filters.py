"""Keep My Tasks search and selectors independent across rerenders."""

import streamlit as st


_DEADLINES = {
    "due_today": "Due Today", "upcoming": "Upcoming", "overdue": "Overdue",
    "potentially_overdue": "Potentially Overdue", "no_deadline": "No Deadline",
}
_PRIORITIES = {"high": "High", "normal": "Normal", "low": "Low"}
_SORTS = {"deadline": "Deadline first", "priority": "Priority first", "title": "Task name (A–Z)"}


def _preferences() -> dict:
    return st.session_state.setdefault(
        "task_list_preferences", {"q": "", "deadline": [], "priority": [], "sort": "deadline"}
    )


def _widget(field: str) -> str:
    return f"task_filter_{field}"


def _assign(field: str, value) -> None:
    _preferences()[field] = value
    st.session_state[_widget(field)] = value


def _remember(field: str) -> None:
    _preferences()[field] = st.session_state[_widget(field)]


def clear_filters() -> None:
    _assign("deadline", [])
    _assign("priority", [])


def open_metric(deadline: str | None, priority: str | None) -> None:
    _assign("q", "")
    _assign("deadline", [deadline] if deadline else [])
    _assign("priority", [priority] if priority else [])


def render_task_filters() -> None:
    for field, value in _preferences().items():
        if _widget(field) not in st.session_state:
            st.session_state[_widget(field)] = value

    with st.container(key="my_task_filters"):
        st.text_input(
            "Search tasks", placeholder="Search by task title, subject or sender...", icon=":material/search:",
            label_visibility="collapsed", max_chars=200, key=_widget("q"),
            on_change=_remember, args=("q",),
        )
        st.pills(
            "Deadline", tuple(_DEADLINES), format_func=_DEADLINES.__getitem__,
            selection_mode="multi", key=_widget("deadline"), on_change=_remember, args=("deadline",),
        )
        priority, clear = st.columns([3, 1], vertical_alignment="bottom")
        priority.pills(
            "Priority", tuple(_PRIORITIES), format_func=_PRIORITIES.__getitem__,
            selection_mode="multi", key=_widget("priority"), on_change=_remember, args=("priority",),
        )
        clear.button("Clear all", key="clear_task_filters", on_click=clear_filters, width="stretch")


def view_params(view: str) -> list[tuple[str, str]]:
    parameters = [("view", view)]
    if view == "pending":
        preferences = _preferences()
        parameters.extend(("deadline", value) for value in preferences["deadline"])
        parameters.extend(("priority", value) for value in preferences["priority"])
        if preferences["q"]:
            parameters.append(("q", preferences["q"]))
        if preferences["sort"] != "deadline":
            parameters.append(("sort", preferences["sort"]))
    return parameters


def render_count_and_sort(matched: int, total: int) -> None:
    with st.container(key="task_result_toolbar"):
        count, sort = st.columns([1.35, 1], vertical_alignment="center")
        count.caption(f"Showing {matched} of {total} tasks")
        sort.selectbox(
            "Sort tasks", tuple(_SORTS), format_func=_SORTS.__getitem__,
            label_visibility="collapsed", key=_widget("sort"), on_change=_remember, args=("sort",),
        )
