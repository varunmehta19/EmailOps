"""Run the actual FastAPI and Streamlit apps with isolated data and fake providers."""

from datetime import date, datetime, timedelta, timezone
import json
import os
import re
from pathlib import Path
import socket
import subprocess
import sys
from threading import Event, Thread
from time import monotonic, sleep
from unittest.mock import Mock
from uuid import uuid4

import httpx
from fastapi.responses import JSONResponse
from playwright.sync_api import expect, sync_playwright
from sqlalchemy import delete, select
import uvicorn

from verification.disposable_mysql import require_disposable

require_disposable()
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.dashboard_sessions import COOKIE
from test_local_api import _BROWSER_TOKEN, create_app
from app.auth import OutlookReauthenticationRequired
from app.database import SessionLocal
from app.local_account import SignInState
from app.models import CalendarSettings, Email, ProcessingLog, Reminder, Task, User
from app.reminder_service import reconcile_reminders
from app.task_timing import ist_now
import app.real_email_service as extraction
import app.sync_jobs as jobs


dashboard_fault = Event()


root = Path(__file__).resolve().parents[1]
identifier = uuid4().hex
address = f"browser-{identifier}@example.invalid"
authenticated = Event()
revoked = Event()
manual = "--manual" in sys.argv
manual_syncs = 0
continue_graph = Event()
graph_started = Event()
requests = []
stamp = datetime.now(timezone.utc).isoformat()
token = "synthetic-browser-api-key"
recipients = [
    {"emailAddress": {"name": "Demo Owner", "address": address}},
    {"emailAddress": {"name": "Other Person", "address": "other@example.invalid"}},
]
subjects = ("Synthetic report request", "Synthetic uncertain request", "Two date options", "Urgent source")
messages = {
    f"{identifier}-{index}": {
        "id": f"{identifier}-{index}", "parentFolderId": "inbox", "subject": subject,
        "receivedDateTime": stamp, "internetMessageId": f"<{identifier}-{index}@example.invalid>",
        "toRecipients": recipients, "ccRecipients": [], "hasAttachments": False,
        "from": {"emailAddress": {"name": "Synthetic Sender", "address": "sender@example.invalid"}},
        "body": {"contentType": "text", "content": body},
        "webLink": f"https://outlook.live.com/owa/?ItemID=Synthetic{index}",
    }
    for index, (subject, body) in enumerate(zip(subjects, (
        "Demo, please send the synthetic report today.",
        "Someone needs to archive the synthetic notes.",
        "Demo, please file the checklist by 18 December 2090 or 21 December 2090.",
        "Demo, urgently review the brief.",
    ), strict=True))
}


class SyntheticGraph:
    personal_mailbox = True

    def get_user_profile(self):
        global manual_syncs
        if manual:
            manual_syncs += 1
            if manual_syncs == 2:
                revoked.set()
            sleep(1.5)
        if revoked.is_set():
            raise OutlookReauthenticationRequired("Synthetic credentials expired.")
        graph_started.set()
        if not continue_graph.wait(20):
            raise RuntimeError("Synthetic sync release timed out.")
        return {"mail": address, "displayName": "Demo Owner"}

    def get_initial_delta(self):
        return list(messages.values()), "synthetic-checkpoint"

    def get_incremental_delta(self, _checkpoint):
        return [], "synthetic-next-checkpoint"

    def get_folder_metadata(self, name):
        return {"id": name}

    def get_message_metadata(self, item):
        return messages[item]

    def get_message_metadata_batch(self, ids):
        return {item: (200, self.get_message_metadata(item)) for item in ids}

    def get_inbox_message(self, item):
        return messages[item]


class SyntheticSignIn:
    def __init__(self):
        self.started = False

    def start(self):
        self.started = True
        self.started_at = monotonic()
        return self.snapshot()

    def snapshot(self):
        if manual and self.started and revoked.is_set() and monotonic() - self.started_at >= 3:
            revoked.clear()
            self.started = False
        if authenticated.is_set() and not revoked.is_set():
            return SignInState(state="complete")
        if self.started:
            return SignInState(state="waiting", verification_url="https://microsoft.com/devicelogin",
                               user_code="MOCK-CODE")
        return SignInState()

    def close(self):
        pass


def reply(request):
    if request.url.host != "generativelanguage.googleapis.com":
        raise AssertionError("Unexpected host in the synthetic SDK transport.")
    wire = json.loads(request.content)
    subject = json.loads(wire["contents"][0]["parts"][0]["text"])["subject"]
    requests.append(subject)
    title, quote, owner, deadline, urgency = {
        subjects[0]: ("Send the synthetic report", "send the synthetic report", "Demo", "today", None),
        subjects[1]: ("Archive the synthetic notes", "archive the synthetic notes", None, None, None),
        subjects[2]: ("File the checklist", "file the checklist", "Demo", "18 December 2090 or 21 December 2090", None),
        subjects[3]: ("Review the brief", "review the brief", "Demo", None, "urgently"),
    }[subject]
    payload = {"tasks": [{
        "title": title, "owner": owner, "due_date": None, "priority": "high" if urgency else "normal",
        "requires_review": False,
        "evidence": {"task": quote, "owner": owner, "deadline": deadline, "priority": urgency},
    }]}
    return extraction.httpx2.Response(200, json={"candidates": [{
        "finishReason": "STOP", "content": {"parts": [{"text": json.dumps(payload)}]},
    }]})


def cleanup():
    with SessionLocal.begin() as session:
        user = session.scalar(select(User).where(User.ms_email == address))
        if user is None:
            return
        tasks = select(Task.id).where(Task.user_id == user.id)
        emails = select(Email.id).where(Email.user_id == user.id)
        session.execute(delete(Reminder).where(Reminder.task_id.in_(tasks)))
        session.execute(delete(ProcessingLog).where(ProcessingLog.email_id.in_(emails)))
        session.execute(delete(Task).where(Task.user_id == user.id))
        session.execute(delete(Email).where(Email.user_id == user.id))
        session.execute(delete(CalendarSettings).where(CalendarSettings.user_id == user.id))
        session.delete(user)


def add_notification_fixtures():
    with SessionLocal.begin() as session:
        user_id = session.scalar(select(User.id).where(User.ms_email == address))
        email_id = session.scalar(select(Email.id).where(Email.user_id == user_id).limit(1))
        session.add_all([
            Task(user_id=user_id, email_id=email_id, title=f"Synthetic alert {number}" + (
                " with a long task title to verify that wrapped notification text stays clear of the unread indicator"
                if number > 1 else ""
            ), source="llm",
                 due_date=date(2026, 1, 1), dedupe_hash=f"{identifier}{number:032x}")
            for number in range(1, 4)
        ])


def seed_manual_acceptance():
    today = ist_now().date()
    instant = datetime.now(timezone.utc)
    examples = [
        ("Send the launch checklist", 0, "pending", None, False),
        ("Review the expense summary", -3, "pending", None, False),
        ("Confirm the workshop slides", -1, "pending", None, False),
        ("Prepare the planning agenda", 4, "pending", None, False),
        ("File the access request", 1, "pending", None, False),
        ("Archive the draft agenda", None, "pending", "low", False),
        ("Confirm who owns the supplier follow-up", None, "pending", None, True),
        ("Submit the meeting minutes", -2, "done", "normal", False),
        ("Replace the superseded outline", None, "dismissed", "low", False),
    ]
    with SessionLocal.begin() as session:
        user = User(ms_email=address, display_name="Demo Owner", auto_sync_minutes=None,
                    last_sync_at=instant.replace(tzinfo=None))
        session.add(user)
        session.flush()
        for index, (title, offset, status, priority, review) in enumerate(examples):
            email = Email(user_id=user.id, graph_message_id=f"manual-{identifier}-{index}",
                          subject=f"Acceptance fixture · {title}", sender_name="Synthetic Sender",
                          received_at=instant.replace(tzinfo=None), status="processed")
            session.add(email)
            session.flush()
            due = today + timedelta(days=offset) if offset is not None else None
            alternatives = [due.isoformat(), (today + timedelta(days=2)).isoformat()] if index == 2 else None
            session.add(Task(user_id=user.id, email_id=email.id, title=title, source="llm", status=status,
                             priority=priority or "normal", priority_locked=priority is not None, due_date=due,
                             deadline_alternatives=alternatives, dedupe_hash=f"{identifier}{index:032x}",
                             needs_review=review, review_reasons=["Ownership is unclear in the synthetic request."] if review else None,
                             completed_at=instant.replace(tzinfo=None) if status == "done" else None))
        _, reminders = reconcile_reminders(session, user.id, instant)
        if reminders:
            reminders[-1].reminder.read_at = instant.replace(tzinfo=None)
    authenticated.set()
    continue_graph.set()


def wait_for_server(base):
    deadline = monotonic() + 25
    with httpx.Client(trust_env=False, timeout=1) as client:
        while monotonic() < deadline:
            try:
                if client.get(base + "/_stcore/health").is_success:
                    return
            except httpx.HTTPError:
                pass
            sleep(.15)
    raise RuntimeError("Synthetic Streamlit server did not start.")


def check_header_scrolling(page, header, title, appearance):
    main = page.get_by_test_id("stMain")
    buttons = header.locator(
        '.st-key-sync_now button:visible, .st-key-notifications_icon button:visible, '
        '.st-key-settings_icon button:visible'
    )
    expect(buttons).to_have_count(3)
    # Empty views need extra scroll range to exercise the same toolbar geometry.
    scroll_space = page.add_style_tag(content='[data-testid="stMainBlockContainer"] {min-height: calc(100vh + 80px)}')
    try:
        main.evaluate("node => node.scrollTop = 32")
        assert main.evaluate("node => node.scrollTop") == 32
        for button in buttons.all():
            assert button.evaluate("""node => {
                const bounds = node.getBoundingClientRect();
                const banner = document.querySelector('[data-testid=stHeader]').getBoundingClientRect();
                const x = bounds.left + bounds.width / 2;
                return bounds.top > 0 && bounds.top < banner.bottom &&
                    [bounds.top + 3, bounds.bottom - 3].every(y => node.contains(document.elementFromPoint(x, y)));
            }""")
        slug = title.lower().replace(" ", "-")
        output = Path(os.environ["TEMP"]) / f"emailops-minor-scroll-{slug}-{appearance.lower()}.png"
        page.screenshot(path=str(output), animations="disabled")
    finally:
        main.evaluate("node => node.scrollTop = 0")
        scroll_space.evaluate("node => node.remove()")


def check_details_reset(page, card, original_view, destination):
    show = card.get_by_role("button", name="Show task details", exact=True)
    hide = card.get_by_role("button", name="Hide task details", exact=True)
    show.click()
    expect(hide).to_be_visible()
    page.get_by_role("link", name=destination, exact=True).click()
    expect(page.get_by_role("heading", name=destination, exact=True)).to_be_visible(timeout=20000)
    expect(card).to_have_count(0)
    page.get_by_role("link", name=original_view, exact=True).click()
    expect(show).to_be_visible(timeout=20000)


def browser_checks(base):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            channel="msedge", headless=True,
            args=["--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1",
                  "--disable-background-networking"],
        )
        page = browser.new_page(color_scheme="dark", viewport={"width": 1440, "height": 900})
        page.context.add_cookies([{"name": COOKIE, "value": _BROWSER_TOKEN, "url": base}])
        page.set_default_timeout(20000)
        page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(base + "/") else route.abort())
        page.goto(base)
        page.get_by_role("button", name="Connect Outlook", exact=True).wait_for()
        page.get_by_role("button", name="Connect Outlook").click()
        page.get_by_text("MOCK-CODE", exact=True).wait_for()
        authenticated.set()
        page.get_by_text("Not synced yet", exact=True).wait_for()
        page.get_by_role("button", name="Sync now").click()
        assert graph_started.wait(10)
        reload = page.get_by_role("button", name="Sync now", exact=True).first
        expect(reload).to_be_disabled(timeout=12000)
        expect(reload.get_by_test_id("stIconMaterial")).to_have_css("animation-name", "eo-spin")
        continue_graph.set()
        expect(page.locator(".eo-sync-time")).to_have_text(
            re.compile(r"Last synced: \d{2}/\d{2}/\d{2}, \d{1,2}:\d{2} (?:AM|PM) IST"),
        )
        page.get_by_role("heading", name="Send the synthetic report").wait_for()
        assert sorted(requests) == sorted(subjects)
        page.get_by_role("link", name="My Tasks").click()
        page.get_by_text("Showing 3 of 3 tasks").wait_for()
        page.get_by_text("18 December 2090 or 21 December 2090", exact=False).wait_for()
        search = page.get_by_role("textbox", name="Search tasks")
        search.fill("report")
        search.press("Enter")
        page.get_by_text("Showing 1 of 3 tasks").wait_for()
        card = page.locator('[class*="st-key-taskcard_pending_"]').filter(has_text="Send the synthetic report")
        edit = card.get_by_role("button", name="Edit", exact=True)
        edit.click()
        title = card.get_by_role("textbox", name="Task title")
        title.fill("Unsaved synthetic draft")
        expect(page.get_by_role("dialog")).to_have_count(0)
        card.get_by_role("button", name="Cancel", exact=True).click()
        expect(title).to_have_count(0)
        expect(card.get_by_role("heading", name="Send the synthetic report")).to_be_visible()
        edit.click()
        title.fill(" ")
        card.get_by_role("button", name="Save Changes").click()
        expect(card.get_by_text("Enter a task title.")).to_be_visible()
        title.fill("Send revised synthetic report")
        expect(card.get_by_role("textbox", name="Alternative dates")).to_have_count(0)
        card.get_by_role("textbox", name="Notes").fill("Synthetic local note")
        card.get_by_role("button", name="Save Changes").click()
        page.get_by_role("heading", name="Send revised synthetic report").wait_for()
        assert search.input_value() == "report"
        card = page.locator('[class*="st-key-taskcard_pending_"]').filter(has_text="Send revised synthetic report")
        card.get_by_role("button", name="Show task details").click()
        expect(card.get_by_text("Synthetic local note", exact=True)).to_be_visible()
        search.fill("")
        search.press("Enter")
        page.get_by_text("Showing 3 of 3 tasks").wait_for()
        expect(card.get_by_role("button", name="Hide task details", exact=True)).to_be_visible()
        titles = page.locator('[class*="st-key-taskcard_pending_"] h3')
        expect(titles).to_have_text(["Review the brief", "Send revised synthetic report", "File the checklist"])
        urgent = page.locator('[class*="st-key-taskcard_pending_"]').filter(has_text="Review the brief")
        expect(urgent.get_by_text("Due Today", exact=True)).to_be_visible()
        page.get_by_role("combobox", name="Sort tasks").click()
        page.get_by_role("option", name="Priority first").click()
        expect(titles).to_have_text(["Review the brief", "Send revised synthetic report", "File the checklist"])
        deadline_filter = page.locator(".st-key-task_filter_deadline")
        priority_filter = page.locator(".st-key-task_filter_priority")
        for deadline in ("Due Today", "Upcoming"):
            deadline_filter.get_by_role("button", name=deadline, exact=True).click()
        expect(titles).to_have_text(["Review the brief", "Send revised synthetic report", "File the checklist"])
        page.keyboard.press("Escape")
        priority_filter.get_by_role("button", name="Normal", exact=True).click()
        expect(titles).to_have_text(["File the checklist"])
        page.keyboard.press("Escape")
        page.locator(".st-key-clear_task_filters button").click()
        expect(titles).to_have_text(["Review the brief", "Send revised synthetic report", "File the checklist"])
        page.get_by_role("link", name="Needs Review").click()
        expect(page.get_by_role("heading", name="Needs Review", exact=True)).to_have_css("font-size", "28px")
        check_details_reset(page, page.locator('[class*="st-key-taskcard_review_"]').first, "Needs Review", "Dashboard")
        page.get_by_role("button", name="This is my task").click()
        page.get_by_text("No tasks here.").wait_for()
        page.get_by_role("link", name="My Tasks").click()
        review_card = page.locator('[class*="st-key-taskcard_pending_"]').filter(has_text="Archive the synthetic notes")
        expect(review_card.get_by_text("Not specified", exact=True)).to_be_visible()
        review_card.get_by_role("button", name="Discard", exact=True).click()
        discard = page.get_by_role("dialog", name="Are you sure you want to discard this task?")
        discard.get_by_role("button", name="Discard", exact=True).click()
        expect(discard).to_have_count(0)
        page.get_by_role("link", name="Discarded").click()
        expect(page.get_by_role("heading", name="Discarded", exact=True)).to_have_css("font-size", "28px")
        check_details_reset(page, page.locator('[class*="st-key-taskcard_discarded_"]').first, "Discarded", "Dashboard")
        page.get_by_role("button", name="Restore", exact=True).click()
        page.get_by_text("No tasks here.").wait_for()
        page.get_by_role("link", name="Dashboard").click()
        page.get_by_role("heading", name="Requires Attention").wait_for()
        gear = page.get_by_test_id("stPopoverButton").filter(has_text="Settings", visible=True)
        bell = page.get_by_test_id("stPopoverButton").filter(has_text="Notifications", visible=True)
        heading = page.locator("h1").first
        position = heading.bounding_box()["y"]
        gear.click()
        expect(gear).to_have_attribute("aria-expanded", "true")
        assert heading.bounding_box()["y"] == position
        bell.click()
        expect(gear).to_have_attribute("aria-expanded", "false")
        expect(bell).to_have_attribute("aria-expanded", "true")
        bell.click()
        expect(bell).to_have_attribute("aria-expanded", "false")
        expect(page.get_by_role("dialog")).to_have_count(0)
        with SessionLocal.begin() as session:
            user = session.scalar(select(User).where(User.ms_email == address))
            session.add(CalendarSettings(user_id=user.id, enabled=True, connection="connected",
                                         last_synced_at=user.last_sync_at))
        for appearance, color in (("Light", "#f7f8fa"), ("Dark", "#141517")):
            headings = page.get_by_test_id("stPopoverBody").locator("strong").filter(
                has_text=re.compile(r"^(?:Email Sync|Reminders|Calendar Sync)$")
            )
            expect(gear).to_have_attribute("aria-expanded", "false")
            gear.click()
            expect(headings).to_have_text(["Email Sync", "Reminders", "Calendar Sync"])
            expect(page.get_by_role("button", name="Authorize Calendar")).to_have_count(0)
            expect(page.get_by_text("Calendar connected", exact=True)).to_have_count(0)
            expect(page.get_by_text("Automatically checks Outlook for new emails.", exact=True)).to_be_visible()
            expect(page.locator(".eo-settings-sync-time")).to_have_count(1)
            page.locator(".st-key-appearance_picker").get_by_text(appearance, exact=True).click()
            page.wait_for_function(
                "color => getComputedStyle(document.documentElement).getPropertyValue('--eo-bg').trim() === color",
                arg=color,
            )
            output = Path(os.environ["TEMP"]) / f"emailops-phase3-integrated-{appearance.lower()}.png"
            close_settings = page.locator(".st-key-close_settings_icon button:visible").first
            close_settings.scroll_into_view_if_needed()
            expect(close_settings).to_be_in_viewport()
            account_card = page.locator(".st-key-connected_account")
            expect(account_card.get_by_text("Outlook Connected", exact=True)).to_be_in_viewport()
            expect(account_card.get_by_test_id("stText")).to_have_text(address)
            expect(account_card.get_by_text("Connected Account", exact=True)).to_have_count(0)
            calendar_toggle = page.locator(".st-key-calendar_sync_picker label")
            calendar_toggle.click()
            confirmation = page.locator(".st-key-calendar_disable_confirmation")
            expect(gear).to_have_attribute("aria-expanded", "true")
            expect(page.get_by_role("dialog")).to_have_count(1)
            expect(confirmation.get_by_text("Turn off calendar sync?", exact=True)).to_be_visible()
            expect(confirmation.get_by_role("button")).to_have_text(["Cancel", "Turn Off and Remove Events"])
            cancel = confirmation.get_by_role("button", name="Cancel", exact=True)
            confirm = confirmation.get_by_role("button", name="Turn Off and Remove Events", exact=True)
            cancel.focus()
            page.keyboard.press("Tab")
            expect(confirm).to_be_focused()
            expect(confirm).to_have_css("outline-width", "2px")
            cancel.hover()
            expect(cancel).to_have_css("color", "rgb(24, 33, 47)" if appearance == "Light" else "rgb(241, 243, 245)")
            page.mouse.down()
            expect(cancel).to_have_css("background-color",
                                       "rgb(226, 229, 233)" if appearance == "Light" else "rgb(54, 57, 62)")
            page.mouse.up()
            expect(confirmation).to_have_count(0)
            expect(gear).to_have_attribute("aria-expanded", "true")
            expect(calendar_toggle).to_be_visible()
            # Allow the brief Streamlit redraw fade to finish before capturing.
            page.wait_for_timeout(500)
            page.screenshot(path=str(output), animations="disabled")
            page.locator("h1").first.click(position={"x": 15, "y": 15})
            expect(gear).to_have_attribute("aria-expanded", "false")
            dashboard_fault.set()
            try:
                page.reload()
                warning = page.locator(".st-key-dashboard_load_notice").get_by_text("The dashboard could not be loaded.")
                expect(warning).to_be_visible()
                expect(warning).to_have_css(
                    "color", "rgb(24, 33, 47)" if appearance == "Light" else "rgb(241, 243, 245)",
                )
            finally:
                dashboard_fault.clear()
            page.reload()
            expect(page.get_by_role("heading", name="Requires Attention", exact=True)).to_be_visible()
            sidebar = page.get_by_test_id("stSidebar")
            collapse = sidebar.get_by_test_id("stSidebarCollapseButton").locator("button")
            expand = page.locator('button[data-testid="stExpandSidebarButton"], [data-testid="stExpandSidebarButton"] button')
            expect(sidebar).to_have_attribute("data-collapsed", "false")
            collapse.press("Enter")
            expect(sidebar).to_have_attribute("data-collapsed", "true")
            expect(expand).to_be_in_viewport()
            assert expand.bounding_box()["y"] < page.locator(".eo-wordmark").bounding_box()["y"]
            expand.click()
            expect(sidebar).to_have_attribute("data-collapsed", "false")
            header = page.locator(".st-key-app_header")
            expect(header.locator(".eo-wordmark")).to_have_css("font-size", "38px")
            expect(header.locator(".eo-wordmark")).to_have_css("font-weight", "750")
            assert collapse.bounding_box()["x"] < header.bounding_box()["x"]
            heading = page.get_by_role("heading", name="Dashboard", exact=True)
            expect(heading).to_have_css("font-size", "28px")
            header_bounds = header.bounding_box()
            assert 31 <= heading.bounding_box()["y"] - (header_bounds["y"] + header_bounds["height"]) <= 34
            attention = page.get_by_role("heading", name="Requires Attention", exact=True)
            expect(attention).to_have_css("font-size", "24px")
            expect(attention).to_have_css("font-weight", "600")
            expect(header.locator(".st-key-header_actions")).to_have_css("border-left-width", "1px")
            expect(header.locator(".eo-sync-time")).to_have_text(
                re.compile(r"Last synced: \d{2}/\d{2}/\d{2}, \d{1,2}:\d{2} (?:AM|PM) IST")
            )
            expect(header.get_by_text("Outlook Connected", exact=True).filter(visible=True)).to_have_count(0)
            task_title = "Send revised synthetic report"
            attention_card = page.locator('[class*="st-key-taskcard_attention_"]').filter(has_text=task_title)
            check_details_reset(page, attention_card, "Dashboard", "My Tasks")
            page.get_by_role("link", name="My Tasks", exact=True).click()
            pending_card = page.locator('[class*="st-key-taskcard_pending_"]').filter(has_text=task_title)
            check_details_reset(page, pending_card, "My Tasks", "Dashboard")
            page.get_by_role("link", name="Dashboard", exact=True).click()
            expect(attention_card).to_be_visible()
            page.screenshot(path=str(Path(os.environ["TEMP"]) / f"emailops-targeted-header-{appearance.lower()}.png"),
                            animations="disabled")
            for title in ("My Tasks", "Needs Review", "Completed", "Discarded", "Dashboard"):
                page.get_by_role("link", name=title, exact=True).click()
                heading = page.get_by_role("heading", name=title, exact=True)
                if title in ("Needs Review", "Completed", "Discarded"):
                    expect(page.get_by_text("No tasks here.", exact=True)).to_be_visible()
                    expect(heading).to_have_count(0)
                    if title == "Needs Review":
                        page.screenshot(path=str(Path(os.environ["TEMP"]) / f"emailops-targeted-empty-{appearance.lower()}.png"),
                                        animations="disabled")
                else:
                    expect(heading).to_have_css("font-size", "28px")
                    expect(heading).to_have_css("font-weight", "600")
                    content = (page.locator('.st-key-dashboard_metrics button').first if title == "Dashboard"
                               else page.get_by_role("textbox", name="Search tasks"))
                    expect(content).to_be_visible()
                    heading_bounds = heading.bounding_box()
                    assert 22 <= content.bounding_box()["y"] - (heading_bounds["y"] + heading_bounds["height"]) <= 26
                    output = Path(os.environ["TEMP"]) / f"emailops-minor-top-{title.lower().replace(' ', '-')}-{appearance.lower()}.png"
                    page.screenshot(path=str(output), animations="disabled")
                expect(header).to_be_visible()
                check_header_scrolling(page, header, title, appearance)
            collapse.click()
            expect(sidebar).to_have_attribute("data-collapsed", "true")
            page.set_viewport_size({"width": 420, "height": 850})
            for locator in (expand, header.locator(".eo-sync-time"), reload, bell, gear):
                expect(locator).to_be_in_viewport()
                bounds = locator.bounding_box()
                assert 0 <= bounds["x"] < bounds["x"] + bounds["width"] <= 420
            page.screenshot(path=str(Path(os.environ["TEMP"]) / f"emailops-targeted-header-420-{appearance.lower()}.png"),
                            animations="disabled")
            gear.click()
            expect(account_card.get_by_text("Outlook Connected", exact=True)).to_be_in_viewport()
            for stamps in (header.locator(".eo-sync-time").filter(visible=True), page.locator(".eo-settings-sync-time")):
                for stamp in stamps.all():
                    assert stamp.evaluate("(el) => el.scrollWidth <= el.clientWidth + 1 && getComputedStyle(el).whiteSpace === 'nowrap'")
            page.wait_for_timeout(500)
            page.screenshot(path=str(Path(os.environ["TEMP"]) / f"emailops-targeted-settings-420-{appearance.lower()}.png"),
                            animations="disabled")
            page.locator(".st-key-close_settings_icon button:visible").click()
            expect(gear).to_have_attribute("aria-expanded", "false")
            page.set_viewport_size({"width": 1440, "height": 900})
            expand.click()
            expect(sidebar).to_have_attribute("data-collapsed", "false")
            bell.click()
            expect(bell).to_have_attribute("aria-expanded", "true")
            active_alert = page.locator('[class*="st-key-open_alert_"] button:visible').first
            active_alert.evaluate("""async button => {
                await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
                const panel = button.closest('[data-testid="stPopoverBody"]');
                const finite = panel.getAnimations({subtree: true})
                    .filter(animation => animation.effect.getTiming().iterations !== Infinity);
                await Promise.allSettled(finite.map(animation => animation.finished));
            }""")
            page.wait_for_timeout(500)
            page.screenshot(path=str(Path(os.environ["TEMP"]) / f"emailops-recovery-alerts-{appearance.lower()}.png"),
                            animations="disabled")
            page.locator("h1").first.click(position={"x": 15, "y": 15})
            expect(bell).to_have_attribute("aria-expanded", "false")
            edit_attention = page.locator('[class*="st-key-taskcard_attention_"]').filter(has_text="Send revised synthetic report").get_by_role("button", name="Edit", exact=True)
            edit_attention.click()
            form = page.get_by_test_id("stForm")
            title = form.get_by_role("textbox", name="Task title")
            expect(title).to_be_visible()
            surface = "rgb(35, 37, 41)" if appearance == "Dark" else "rgb(255, 255, 255)"
            expect(title).to_have_css("background-color", surface)
            expect(form.get_by_role("textbox", name="Notes")).to_have_css("background-color", surface)
            expect(form.get_by_test_id("stDateInputField")).to_have_css("background-color", surface)
            expect(form.get_by_role("button", name="Cancel", exact=True)).to_have_css("background-color", surface)
            edit_capture = Path(os.environ["TEMP"]) / f"emailops-phase3-inline-{appearance.lower()}.png"
            form.screenshot(path=str(edit_capture))
            page.get_by_role("button", name="Cancel", exact=True).click()
        gear.click()
        expect(gear).to_have_attribute("aria-expanded", "true")
        page.locator(".st-key-appearance_picker").get_by_text("System", exact=True).click()
        expect(page.locator(".eo-system")).to_have_count(1)
        page.emulate_media(color_scheme="light")
        page.wait_for_function("getComputedStyle(document.documentElement).getPropertyValue('--eo-bg').trim() === '#f7f8fa'")
        page.locator("h1").first.click(position={"x": 15, "y": 15})
        expect(gear).to_have_attribute("aria-expanded", "false")
        add_notification_fixtures()
        page.wait_for_function("""() => {
            const button = document.querySelector('.st-key-notifications_icon button');
            return button && getComputedStyle(button, '::after').content === '"5"';
        }""")
        bell.click()
        expect(bell).to_have_attribute("aria-expanded", "true")
        latest = page.locator('[class*="st-key-read_alert_"] button:visible')
        expect(latest).to_have_count(3, timeout=12000)
        page.get_by_role("button", name="View all alerts").click()
        expect(latest).to_have_count(5, timeout=12000)
        for color, background in (("dark", "#141517"), ("light", "#f7f8fa")):
            page.emulate_media(color_scheme=color)
            page.wait_for_function(
                "bg => getComputedStyle(document.documentElement).getPropertyValue('--eo-bg').trim() === bg",
                arg=background,
            )
            long_card = page.locator('[class*="st-key-alert_unread_"]:visible').filter(
                has_text="wrapped notification text",
            ).first
            assert long_card.evaluate("""card => {
                const dot = getComputedStyle(card, '::after');
                const bounds = card.getBoundingClientRect();
                return card.querySelector('button').getBoundingClientRect().right <=
                    bounds.right - parseFloat(dot.right) - parseFloat(dot.width);
            }""")
            page.wait_for_timeout(500)
            page.screenshot(path=str(Path(os.environ["TEMP"]) / f"emailops-refined-alerts-{color}.png"),
                            animations="disabled")
        expect(page.get_by_text("Send revised synthetic report", exact=True).last).to_be_visible()
        latest.first.click()
        expect(latest).to_have_count(4, timeout=12000)
        alert = page.get_by_role("button", name="Synthetic alert 1", exact=False)
        alert.click()
        expect(page.get_by_role("heading", name="My Tasks")).to_be_visible()
        expect(page.get_by_role("heading", name="Synthetic alert 1", exact=True)).to_be_visible()
        expect(bell).to_have_attribute("aria-expanded", "false")
        page.get_by_role("link", name="Dashboard").click()
        bell.click()
        page.get_by_role("button", name="Mark all as read", exact=True).click()
        page.get_by_role("button", name="Mark all as read", exact=True).wait_for(state="hidden")
        if bell.get_attribute("aria-expanded") == "false":
            bell.click()
        page.get_by_role("button", name="Clear all", exact=True).click()
        if bell.get_attribute("aria-expanded") == "false":
            bell.click()
        page.get_by_text("No notifications", exact=True).wait_for()
        page.set_viewport_size({"width": 1000, "height": 850})
        narrow = page.locator('[class*="st-key-taskcard_attention_"]').filter(has_text="Send revised synthetic report")
        expect(narrow.get_by_role("button", name="Edit", exact=True)).to_be_visible()
        expect(narrow.get_by_role("link", name="Outlook", exact=True)).to_be_visible()
        narrow.get_by_role("button", name="Edit", exact=True).click()
        narrow.get_by_role("textbox", name="Deadline time (IST)").fill("17:00")
        narrow.get_by_role("button", name="Save Changes").click()
        expect(narrow.get_by_text("5:00 PM", exact=False)).to_be_visible()
        expect(narrow.get_by_text("5:00 PM IST", exact=False)).to_have_count(0)
        assert narrow.locator(".eo-priority").bounding_box()["x"] > narrow.locator("h3").bounding_box()["x"]
        bounds = narrow.bounding_box()
        assert bounds["x"] + bounds["width"] <= 1001
        page.screenshot(path=str(Path(os.environ["TEMP"]) / "emailops-recovery-alerts-1000px.png"))
        page.set_viewport_size({"width": 1440, "height": 900})
        page.locator("h1").first.click(position={"x": 15, "y": 15})
        expect(bell).to_have_attribute("aria-expanded", "false")
        narrow.get_by_role("button", name="Done", exact=True).click()
        expect(narrow).to_have_count(0)
        page.get_by_role("link", name="Completed").click()
        expect(page.get_by_role("heading", name="Completed", exact=True)).to_have_css("font-size", "28px")
        completed = page.locator('[class*="st-key-taskcard_completed_"]').filter(has_text="Send revised synthetic report")
        check_details_reset(page, completed, "Completed", "Dashboard")
        completed.get_by_role("button", name="Reopen", exact=True).click()
        page.get_by_text("No tasks here.").wait_for()
        revoked.set()
        page.get_by_role("button", name="Sync now", exact=True).click()
        expect(page.get_by_text("Outlook sign-in required.", exact=True)).to_be_visible()
        page.get_by_role("button", name="Reconnect Outlook", exact=True).click()
        page.get_by_text("MOCK-CODE", exact=True).wait_for()
        revoked.clear()
        expect(page.get_by_role("button", name="Sync now", exact=True)).to_be_enabled(timeout=15000)
        browser.close()


def main():
    if manual:
        seed_manual_acceptance()
    jobs.MicrosoftAuth = lambda **_options: object()
    jobs.MicrosoftGraphClient = lambda _auth: SyntheticGraph()
    original_http_client = extraction.httpx2.Client
    extraction.httpx2.Client = lambda **options: original_http_client(
        transport=extraction.httpx2.MockTransport(reply), **options,
    )
    os.environ.update(ENABLE_REAL_EMAIL_EXTRACTION="true", GEMINI_API_KEY="synthetic-browser-key",
                      LLM_CALL_PAUSE_SECONDS="0")
    application = create_app(
        account_reader=lambda: address if authenticated.is_set() else None,
        sign_in_factory=SyntheticSignIn, token_loader=lambda: token, enable_scheduler=True,
        calendar_sync=Mock(),
    )

    @application.middleware("http")
    async def simulate_dashboard_load_error(request, call_next):
        if dashboard_fault.is_set() and request.url.path == "/dashboard":
            return JSONResponse({"detail": "Synthetic dashboard loading failure."}, status_code=503)
        return await call_next(request)

    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    api_port = listener.getsockname()[1]
    api = uvicorn.Server(uvicorn.Config(application, log_level="warning", proxy_headers=False))
    api_thread = Thread(target=api.run, kwargs={"sockets": [listener]})
    api_thread.start()
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        ui_port = reservation.getsockname()[1]
    ui = subprocess.Popen([
        sys.executable, "-B", "-m", "streamlit", "run", "tests/browser_dashboard_entry.py",
        "--server.address=127.0.0.1", f"--server.port={ui_port}", "--server.headless=true",
        "--server.fileWatcherType=none", "--browser.gatherUsageStats=false",
    ], cwd=root, env=os.environ | {"EMAILOPS_TEST_API_PORT": str(api_port),
                                  "ENABLE_REAL_EMAIL_EXTRACTION": "false"},
        creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        base = f"http://127.0.0.1:{ui_port}"
        wait_for_server(base)
        if manual:
            print(f"Manual acceptance dashboard: {base}", flush=True)
            ui.wait()
        else:
            browser_checks(base)
            print("Integrated browser verification passed with fake Graph and Gemini, FastAPI, Streamlit and MySQL.")
    finally:
        continue_graph.set()
        ui.terminate()
        ui.wait(timeout=10)
        api.should_exit = True
        api_thread.join(12)
        listener.close()
        cleanup()
    assert not api_thread.is_alive()


if __name__ == "__main__":
    main()
