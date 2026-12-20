"""Verify the local Microsoft callback and dashboard cookie with a synthetic provider."""

from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
import subprocess
import socket
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from threading import Thread
from time import monotonic, sleep

import httpx
from playwright.sync_api import expect, sync_playwright
from sqlalchemy import select
import uvicorn

from verification.disposable_mysql import require_disposable

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app.api as local_api
from app.database import SessionLocal
from app.dashboard_auth import AUTH_ORIGIN, CALLBACK, DASHBOARD_ORIGIN
from app.dashboard_sessions import COOKIE
from app.local_api_security import API_HOST, API_PORT, API_TOKEN_HEADER, local_api_token
from app.dashboard_sessions import DashboardSessions, SESSION_HEADER
from app.models import User
from app.task_timing import ist_now


_BINDING = ("synthetic-workspace-subject", "synthetic-home", "browser-login@example.invalid")
_BROWSER_OPTIONS = {
    "channel": "msedge", "headless": True,
    "args": ["--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1",
             "--disable-background-networking"],
}


class Provider:
    def __init__(self, origin):
        self.origin = origin

    def begin(self):
        return None, {"auth_uri": self.origin + "/", "state": "synthetic-browser-state"}

    def complete(self, transaction, fields):
        assert fields["code"] == "synthetic-browser-code"
        return _BINDING[0]


class SyntheticProviderPage(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        body = f"""<form method="post" action="{CALLBACK}">
          <input name="state" value="synthetic-browser-state">
          <input name="code" value="synthetic-browser-code">
        </form><script>document.querySelector('form').submit()</script>""".encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def _wait(url):
    deadline = monotonic() + 20
    while monotonic() < deadline:
        try:
            if httpx.get(url, trust_env=False, timeout=1).status_code == 200:
                return
        except httpx.RequestError:
            pass
        sleep(.2)
    raise RuntimeError("Synthetic browser server did not start.")


def _start_ui():
    return subprocess.Popen(
        [sys.executable, "-B", "-m", "streamlit", "run", "dashboard.py", "--server.port=8501",
         "--server.fileWatcherType=none"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def _stop_ui(ui):
    ui.terminate()
    ui.wait(timeout=15)


def _runtime_acceptance(playwright, profile, route, token, restart_ui, restart_backend):
    url = DASHBOARD_ORIGIN + "/"

    def open_browser():
        context = playwright.chromium.launch_persistent_context(str(profile), color_scheme="dark", **_BROWSER_OPTIONS)
        context.route("**/*", route)
        return context

    def session_headers(context):
        cookie = next(cookie for cookie in context.cookies() if cookie["name"] == COOKIE)
        return {API_TOKEN_HEADER: token, SESSION_HEADER: cookie["value"]}

    def settings(headers):
        response = httpx.get(AUTH_ORIGIN + "/settings", headers=headers, trust_env=False)
        response.raise_for_status()
        return response.json()

    with open_browser() as context:
        page = context.pages[0]
        page.goto(url)
        page.get_by_role("button", name="Sign in with Microsoft").click()
        expect(page.get_by_role("heading", name="Dashboard")).to_be_visible(timeout=15000)
        headers = session_headers(context)
        initial = settings(headers)
        assert initial["auto_sync_minutes"] == 5
        assert initial["deadline_reminders_enabled"] and initial["overdue_reminders_enabled"]
        page.get_by_test_id("stPopoverButton").filter(has_text="Settings").click()
        sync = page.get_by_role("combobox", name="Automatic synchronization")
        expect(sync).to_have_value("Every 5 minutes")
        assert settings(headers) == initial
        sync.click()
        page.get_by_role("option", name="Every 10 minutes", exact=True).click()
        expect(sync).to_have_value("Every 10 minutes")
        page.reload()
        expect(page.get_by_role("heading", name="Dashboard")).to_be_visible(timeout=15000)
        assert session_headers(context) == headers and settings(headers)["auto_sync_minutes"] == 10

    with open_browser() as context:
        page = context.pages[0]
        page.goto(url)
        expect(page.get_by_role("heading", name="Dashboard")).to_be_visible(timeout=15000)
        assert session_headers(context) == headers
        restart_ui()
        page.goto(url)
        expect(page.get_by_role("heading", name="Dashboard")).to_be_visible(timeout=15000)
        assert session_headers(context) == headers and settings(headers)["auto_sync_minutes"] == 10

        restart_backend()
        assert session_headers(context) == headers
        for path in ("/auth/session", "/settings", "/tasks"):
            assert httpx.get(AUTH_ORIGIN + path, headers=headers, trust_env=False).status_code == 401
        page.goto(url)
        sign_in = page.get_by_role("button", name="Sign in with Microsoft")
        expect(sign_in).to_be_visible(timeout=15000)
        screenshots = Path(os.environ["TEMP"])
        for color, background in (("dark", "#141517"), ("light", "#f7f8fa")):
            page.emulate_media(color_scheme=color)
            page.wait_for_function(
                "bg => getComputedStyle(document.documentElement).getPropertyValue('--eo-bg').trim() === bg",
                arg=background,
            )
            page.screenshot(path=str(screenshots / f"emailops-backend-restart-{color}.png"), animations="disabled")
        sign_in.click()
        expect(page.get_by_role("heading", name="Dashboard")).to_be_visible(timeout=15000)
        refreshed = session_headers(context)
        assert refreshed != headers and settings(refreshed)["auto_sync_minutes"] == 10
        assert settings(refreshed)["deadline_reminders_enabled"] and settings(refreshed)["overdue_reminders_enabled"]
        assert httpx.post(AUTH_ORIGIN + "/auth/logout", headers=refreshed, trust_env=False).status_code == 200
        assert httpx.get(AUTH_ORIGIN + "/auth/session", headers=refreshed, trust_env=False).status_code == 401
        page.goto(url)
        expect(sign_in).to_be_visible(timeout=15000)
        sign_in.click()
        expect(page.get_by_role("heading", name="Dashboard")).to_be_visible(timeout=15000)
        assert settings(session_headers(context))["auto_sync_minutes"] == 10
        page.get_by_test_id("stPopoverButton").filter(has_text="Settings", visible=True).click()
        sync = page.get_by_role("combobox", name="Automatic synchronization")
        expect(sync).to_have_value("Every 10 minutes")
        sync.click()
        page.get_by_role("option", name="Off", exact=True).click()
        expect(sync).to_have_value("Off")
        assert settings(session_headers(context))["auto_sync_minutes"] is None
        restart_backend()
        page.goto(url)
        sign_in.click()
        expect(page.get_by_role("heading", name="Dashboard")).to_be_visible(timeout=15000)
        page.get_by_test_id("stPopoverButton").filter(has_text="Settings", visible=True).click()
        expect(sync).to_have_value("Off")
        assert settings(session_headers(context))["auto_sync_minutes"] is None
        sync.click()
        page.get_by_role("option", name="Every 5 minutes", exact=True).click()
        expect(sync).to_have_value("Every 5 minutes")
        five_minute_headers = session_headers(context)
        assert settings(five_minute_headers)["auto_sync_minutes"] == 5
        page.goto("about:blank")
        restart_ui()
        assert session_headers(context) == five_minute_headers
        assert settings(five_minute_headers)["auto_sync_minutes"] == 5
        page.goto(url)
        expect(page.get_by_role("heading", name="Dashboard")).to_be_visible(timeout=15000)
        page.get_by_test_id("stPopoverButton").filter(has_text="Settings", visible=True).click()
        expect(sync).to_have_value("Every 5 minutes")
        assert settings(session_headers(context))["auto_sync_minutes"] == 5
    print("Refresh, browser reopen and Streamlit restart preserved the session. Backend restart rejected it.")


def run():
    require_disposable()
    for port in (API_PORT, 8501):
        with socket.socket() as probe:
            probe.bind((API_HOST, port))
    with TemporaryDirectory(prefix="emailops-auth-browser-") as directory:
        os.environ["LOCALAPPDATA"] = directory
        token = local_api_token(create=True)
        with SessionLocal.begin() as db:
            assert db.scalar(select(User).where(User.ms_email == _BINDING[2])) is None
            user = User(ms_email=_BINDING[2])
            db.add(user)
            db.flush()
            user_id = user.id
            assert user.auto_sync_minutes == 5
            assert user.deadline_reminders_enabled and user.overdue_reminders_enabled
        provider = ThreadingHTTPServer(("127.0.0.1", 0), SyntheticProviderPage)
        provider_origin = f"http://127.0.0.1:{provider.server_port}"
        provider_worker = Thread(target=provider.serve_forever)
        provider_worker.start()
        origin_patch = patch.object(local_api, "PROVIDER_ORIGINS", {provider_origin})
        origin_patch.start()
        def start_backend():
            sessions = DashboardSessions(directory=directory, clock=ist_now, binding=lambda: _BINDING)
            app = local_api.create_app(
                account_reader=lambda: _BINDING[2], token_loader=lambda: token,
                dashboard_sessions=sessions, browser_login=Provider(provider_origin),
            )
            server = uvicorn.Server(uvicorn.Config(app, host=API_HOST, port=API_PORT, proxy_headers=False,
                                                   access_log=False, log_level="warning"))
            worker = Thread(target=server.run)
            worker.start()
            return server, worker

        server, worker = start_backend()
        ui = None

        def restart_ui():
            nonlocal ui
            _stop_ui(ui)
            ui = _start_ui()
            _wait(DASHBOARD_ORIGIN + "/_stcore/health")

        def restart_backend():
            nonlocal server, worker
            server.should_exit = True
            worker.join(timeout=20)
            assert not worker.is_alive()
            server, worker = start_backend()
            _wait(AUTH_ORIGIN + "/health")

        try:
            _wait(AUTH_ORIGIN + "/health")
            ui = _start_ui()
            _wait(DASHBOARD_ORIGIN + "/_stcore/health")
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(**_BROWSER_OPTIONS)
                context = browser.new_context(color_scheme="dark")
                page = context.new_page()

                def route(request):
                    url = request.request.url
                    if url.startswith((DASHBOARD_ORIGIN + "/", AUTH_ORIGIN + "/", provider_origin + "/")):
                        request.continue_()
                    else:
                        request.abort()

                context.route("**/*", route)
                page.goto(DASHBOARD_ORIGIN + "/")
                sign_in = page.get_by_role("button", name="Sign in with Microsoft")
                try:
                    expect(sign_in).to_be_visible(timeout=15000)
                except AssertionError:
                    print("Synthetic login view:", page.locator("body").inner_text(timeout=3000)[:400])
                    raise
                screenshots = Path(os.environ["TEMP"])
                page.screenshot(path=str(screenshots / "emailops-final-login-dark.png"), animations="disabled")
                page.emulate_media(color_scheme="light")
                page.wait_for_function(
                    "getComputedStyle(document.documentElement).getPropertyValue('--eo-bg').trim() === '#f7f8fa'"
                )
                page.screenshot(path=str(screenshots / "emailops-final-login-light.png"), animations="disabled")
                page.emulate_media(color_scheme="dark")
                expect(page.get_by_role("link", name="My Tasks")).to_have_count(0)
                for color, surface, ink in (
                    ("dark", "rgb(35, 37, 41)", "rgb(241, 243, 245)"),
                    ("light", "rgb(255, 255, 255)", "rgb(24, 33, 47)"),
                ):
                    page.emulate_media(color_scheme=color)
                    sign_in.click()
                    expect(page.get_by_role("heading", name="Dashboard")).to_be_visible(timeout=20000)
                    session = next(cookie for cookie in context.cookies() if cookie["name"] == COOKIE)
                    assert session["httpOnly"] and session["secure"] and session["sameSite"] == "Lax"
                    headers = {API_TOKEN_HEADER: token, SESSION_HEADER: session["value"]}
                    assert httpx.get(AUTH_ORIGIN + "/auth/session", headers=headers, trust_env=False).status_code == 200
                    extra = context.new_page()
                    extra.goto(DASHBOARD_ORIGIN + "/")
                    expect(extra.get_by_role("heading", name="Dashboard")).to_be_visible(timeout=15000)
                    gear = page.get_by_test_id("stPopoverButton").filter(has_text="Settings")
                    gear.click()
                    page.get_by_role("button", name="Sign out").click()
                    dialog = page.get_by_role("dialog").filter(
                        has=page.get_by_role("button", name="Yes", exact=True),
                    )
                    expect(dialog.get_by_role("button", name="Yes", exact=True)).to_be_visible()
                    expect(gear).to_have_attribute("aria-expanded", "false")
                    no = dialog.get_by_role("button", name="No", exact=True)
                    expect(no).to_have_css("background-color", surface)
                    expect(no.locator("p")).to_have_css("color", ink)
                    page.screenshot(path=str(screenshots / f"emailops-refined-signout-{color}.png"),
                                    animations="disabled")
                    no.click()
                    expect(dialog).to_have_count(0)
                    expect(gear).to_have_attribute("aria-expanded", "false")
                    expect(page.get_by_role("heading", name="Dashboard")).to_be_visible()
                    gear.click()
                    page.get_by_role("button", name="Sign out").click()
                    expect(gear).to_have_attribute("aria-expanded", "false")
                    dialog.get_by_role("button", name="Yes", exact=True).click()
                    expect(sign_in).to_be_visible(timeout=15000)
                    expect(extra.get_by_role("button", name="Sign in with Microsoft")).to_be_visible(timeout=15000)
                    assert not any(cookie["name"] == COOKIE for cookie in context.cookies())
                    assert httpx.get(AUTH_ORIGIN + "/auth/session", headers=headers, trust_env=False).status_code == 401
                    extra.close()
                browser.close()
                _runtime_acceptance(playwright, Path(directory) / "browser-profile", route, token,
                                    restart_ui, restart_backend)
        finally:
            if ui is not None:
                _stop_ui(ui)
            server.should_exit = True
            worker.join(timeout=20)
            provider.shutdown()
            provider.server_close()
            provider_worker.join(timeout=5)
            origin_patch.stop()
            with SessionLocal.begin() as db:
                user = db.get(User, user_id)
                if user:
                    db.delete(user)
    print("Synthetic browser login, cookie, revocation and multi-tab sign-out verified.")


if __name__ == "__main__":
    run()
