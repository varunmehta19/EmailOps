
import os

import httpx
from dotenv import load_dotenv

from app.auth import MicrosoftAuth


load_dotenv()


class MicrosoftGraphClient:
    """Manage Microsoft Graph API requests for EmailOps."""

    def __init__(self):
        self.auth = MicrosoftAuth()
        self.base_url = os.getenv("MICROSOFT_GRAPH_BASE_URL")

        if not self.base_url:
            raise ValueError(
                "Microsoft Graph base URL is missing."
            )

        self.base_url = self.base_url.rstrip("/")

    def get_latest_emails(self, limit: int = 5) -> list[dict]:
        """Retrieve the latest emails from the Outlook Inbox."""

        access_token = self.auth.get_access_token()

        headers = {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/json",
        }

        params = {
            "$top": limit,
            "$orderby": "receivedDateTime desc",
            "$select": "id,subject,receivedDateTime,from,webLink",
        }

        response = httpx.get(
            f"{self.base_url}/me/mailFolders/inbox/messages",
            headers=headers,
            params=params,
            timeout=30,
        )

        response.raise_for_status()

        return response.json().get("value", [])
