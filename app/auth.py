
"""Microsoft authentication with encrypted persistent token caching."""

import os

import msal
from dotenv import load_dotenv
from msal_extensions import (
    FilePersistenceWithDataProtection,
    PersistedTokenCache,
)

from app.local_paths import local_app_directory

load_dotenv()

MICROSOFT_SCOPES = ["Mail.Read", "User.Read"]
CALENDAR_SCOPE = "Calendars.ReadWrite"


class OutlookReauthenticationRequired(RuntimeError):
    """Existing credentials cannot authorize Outlook access."""


class MicrosoftAuth:
    """Authenticate Microsoft users and manage cached tokens."""

    def __init__(
        self, *, timeout: float | None = None, allow_interactive: bool = True,
        expected_address: str | None = None, scopes: list[str] | None = None,
    ):
        self.client_id = os.getenv("MICROSOFT_CLIENT_ID")
        self.authority = os.getenv("MICROSOFT_AUTHORITY")
        self.scopes = list(MICROSOFT_SCOPES if scopes is None else scopes)
        self.allow_interactive = allow_interactive
        self.expected_address = expected_address

        if not self.client_id or not self.authority:
            raise ValueError(
                "Microsoft authentication configuration is missing."
            )

        self.cache_directory = local_app_directory()
        self.cache_directory.mkdir(
            parents=True,
            exist_ok=True,
        )

        self.cache_path = (
            self.cache_directory / "msal_token_cache.bin"
        )

        self.persistence = FilePersistenceWithDataProtection(
            str(self.cache_path)
        )

        self.token_cache = PersistedTokenCache(
            self.persistence
        )

        self.client = msal.PublicClientApplication(
            client_id=self.client_id,
            authority=self.authority,
            token_cache=self.token_cache,
            timeout=timeout,
        )

    def get_access_token(self, *, force_refresh: bool = False) -> str:
        """Acquire an access token silently or through device login."""

        accounts = self.client.get_accounts()
        result = None

        if len(accounts) > 1:
            raise RuntimeError(
                "Multiple Microsoft accounts found in the token cache."
            )
        if self.expected_address is not None and (
            not accounts or (accounts[0].get("username") or "").casefold() != self.expected_address.casefold()
        ):
            raise RuntimeError("The cached Microsoft account changed.")

        if accounts:
            options = {"force_refresh": True} if force_refresh else {}
            result = self.client.acquire_token_silent_with_error(scopes=self.scopes, account=accounts[0], **options)

        if not result or "access_token" not in result:
            if not self.allow_interactive:
                if isinstance(result, dict) and result.get("error") not in (
                    None, "invalid_grant", "interaction_required", "login_required", "consent_required",
                ):
                    raise RuntimeError("Outlook authentication could not be completed.")
                raise OutlookReauthenticationRequired("Outlook sign-in is required.")
            flow = self.client.initiate_device_flow(
                scopes=self.scopes
            )

            if "user_code" not in flow:
                raise RuntimeError(
                    "Unable to initiate Microsoft device authentication."
                )

            print(flow["message"])

            result = self.client.acquire_token_by_device_flow(
                flow
            )

        if "access_token" not in result:
            raise RuntimeError(
                result.get(
                    "error_description",
                    "Microsoft authentication failed.",
                )
            )

        return result["access_token"]
