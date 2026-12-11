
import os

import msal
from dotenv import load_dotenv


load_dotenv()


class MicrosoftAuth:
    """Manage Microsoft Graph authentication for EmailOps."""

    def __init__(self):
        self.client_id = os.getenv("MICROSOFT_CLIENT_ID")
        self.authority = os.getenv("MICROSOFT_AUTHORITY")
        self.scopes = ["Mail.Read", "User.Read"]

        if not self.client_id or not self.authority:
            raise ValueError(
                "Microsoft authentication configuration is missing."
            )

        self.client = msal.PublicClientApplication(
            client_id=self.client_id,
            authority=self.authority,
        )

    def get_access_token(self) -> str:
        """Acquire a Microsoft Graph access token."""

        accounts = self.client.get_accounts()
        result = None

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

            result = self.client.acquire_token_by_device_flow(flow)

        if "access_token" not in result:
            raise RuntimeError(
                result.get(
                    "error_description",
                    "Microsoft authentication failed.",
                )
            )

        return result["access_token"]
