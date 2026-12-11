
"""Microsoft authentication with encrypted persistent token caching."""

import os
from pathlib import Path

import msal
from dotenv import load_dotenv
from msal_extensions import (
    FilePersistenceWithDataProtection,
    PersistedTokenCache,
)

load_dotenv()

MICROSOFT_SCOPES = ["Mail.Read", "User.Read"]


class MicrosoftAuth:
    """Authenticate Microsoft users and manage cached tokens."""

    def __init__(self):
        self.client_id = os.getenv("MICROSOFT_CLIENT_ID")
        self.authority = os.getenv("MICROSOFT_AUTHORITY")
        self.scopes = MICROSOFT_SCOPES.copy()

        if not self.client_id or not self.authority:
            raise ValueError(
                "Microsoft authentication configuration is missing."
            )

        local_app_data = os.getenv("LOCALAPPDATA")

        if not local_app_data:
            raise RuntimeError(
                "Windows local application data directory is missing."
            )

        self.cache_directory = (
            Path(local_app_data) / "EmailOps"
        )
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
        )

    def get_access_token(self) -> str:
        """Acquire an access token silently or through device login."""

        accounts = self.client.get_accounts()
        result = None

        if len(accounts) > 1:
            raise RuntimeError(
                "Multiple Microsoft accounts found in the token cache."
            )

        if accounts:
            result = self.client.acquire_token_silent(
                scopes=self.scopes,
                account=accounts[0],
            )

        if not result or "access_token" not in result:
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
