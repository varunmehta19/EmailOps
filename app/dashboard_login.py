"""Local Streamlit sign-in surface and confirmed EmailOps-only sign-out."""

from urllib.parse import urlsplit

import streamlit as st

from app.dashboard_auth import AUTH_ORIGIN, DASHBOARD_ORIGIN
from app.dashboard_client import DashboardUnavailable, api_call


def login_page():
    current = urlsplit(st.context.url or DASHBOARD_ORIGIN)
    if f"{current.scheme}://{current.netloc}" != DASHBOARD_ORIGIN:
        st.html(f'<script>location.replace("{DASHBOARD_ORIGIN}/")</script>', unsafe_allow_javascript=True)
        return
    error = {
        "setup": "The authorized Outlook account must be linked before you can sign in.",
        "failed": "Microsoft sign-in could not be completed. Try again.",
        "denied": "This Microsoft account is not authorized to access this EmailOps workspace.",
    }.get(st.query_params.get("login"), "")
    message = f'<p role="alert">{error}</p>' if error else ""
    st.html(f'''
    <div class="eo-login">
      <section aria-labelledby="eo-login-title">
        <div class="eo-login-icon" aria-hidden="true">
          <span class="material-symbols-rounded">mark_email_read</span>
        </div>
        <h1 id="eo-login-title">EmailOps</h1>
        <p>Automated email-to-task management</p>
        <form method="post" action="{AUTH_ORIGIN}/auth/start">
          <button type="submit">
            <span class="eo-microsoft-mark" aria-hidden="true"><i></i><i></i><i></i><i></i></span>
            Sign in with Microsoft
          </button>
        </form>
        <p class="eo-login-help">Sign in with your Microsoft account to access your workspace.</p>
        {message}
      </section>
    </div>''')


def _dismiss_sign_out():
    st.session_state.pop("show_sign_out", None)


@st.dialog("Are you sure you want to sign out?", dismissible=False)
def confirm_sign_out():
    no, yes = st.columns(2)
    if no.button("No", width="stretch"):
        _dismiss_sign_out()
        st.rerun()
    if yes.button("Yes", type="primary", width="stretch"):
        try:
            api_call("/auth/logout", "POST")
        except DashboardUnavailable:
            st.warning("The session could not be signed out. Try again.")
            return
        st.session_state.clear()
        st.html(f'<script>location.replace("{AUTH_ORIGIN}/auth/clear")</script>', unsafe_allow_javascript=True)
