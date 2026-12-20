"""Microsoft Graph API client for Outlook integration."""

import os
import time
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote

import httpx
from dotenv import load_dotenv

from app.auth import MicrosoftAuth

load_dotenv()

REQUEST_TIMEOUT = 30
DEFAULT_PAGE_SIZE = 50
DEFAULT_LOOKBACK_DAYS = 7
MAX_RETRIES = 3
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}

EMAIL_SELECT_FIELDS = (
    "id",
    "subject",
    "from",
    "toRecipients",
    "ccRecipients",
    "receivedDateTime",
    "body",
    "bodyPreview",
    "webLink",
    "conversationId",
    "internetMessageId",
    "internetMessageHeaders",
    "hasAttachments",
)

EMAIL_PREFER_HEADER = (
    'IdType="ImmutableId", '
    'outlook.body-content-type="text"'
)


class DeltaSyncExpiredError(RuntimeError):
    """Indicate that a saved delta synchronization state has expired."""


class MicrosoftGraphClient:
    """Access Microsoft Graph using delegated authentication."""

    def __init__(self, auth: MicrosoftAuth | None = None):
        self.auth = auth if auth is not None else MicrosoftAuth()
        self.base_url = os.getenv("MICROSOFT_GRAPH_BASE_URL")

        if not self.base_url:
            raise ValueError(
                "Microsoft Graph base URL is missing."
            )

        self.base_url = self.base_url.rstrip("/")

    @property
    def personal_mailbox(self) -> bool:
        """The consumers authority signs in personal Microsoft accounts only."""
        return self.auth.authority.rstrip("/").casefold() == "https://login.microsoftonline.com/consumers"

    def _get_headers(self) -> dict[str, str]:
        """Build authenticated Graph request headers."""

        return {
            "Authorization": (
                f"Bearer {self.auth.get_access_token()}"
            ),
            "Accept": "application/json",
        }

    def _get_email_headers(self) -> dict[str, str]:
        """Build headers for Outlook message retrieval."""

        headers = self._get_headers()
        headers["Prefer"] = EMAIL_PREFER_HEADER

        return headers

    def _validate_graph_url(self, url: str) -> None:
        """Prevent authenticated requests to untrusted hosts."""

        target = httpx.URL(url)
        base = httpx.URL(self.base_url)

        if (
            target.scheme != "https"
            or target.host != base.host
            or target.port != base.port
            or target.username
            or target.password
        ):
            raise ValueError(
                "Invalid Microsoft Graph continuation URL."
            )

    @staticmethod
    def _get_retry_delay(
        response: httpx.Response,
        attempt: int,
    ) -> float:
        """Determine retry delay from Graph or exponential backoff."""

        retry_after = response.headers.get("Retry-After")

        if retry_after:
            try:
                return max(0.0, float(int(retry_after)))
            except ValueError:
                try:
                    retry_at = parsedate_to_datetime(
                        retry_after
                    )

                    if retry_at.tzinfo is None:
                        retry_at = retry_at.replace(
                            tzinfo=timezone.utc
                        )

                    return max(
                        0.0,
                        (
                            retry_at
                            - datetime.now(timezone.utc)
                        ).total_seconds(),
                    )
                except (ValueError, TypeError, OverflowError):
                    pass

        return float(2 ** attempt)

    def _request_json(
        self,
        url: str,
        params: dict | None = None,
        email_request: bool = False,
        page_size: int | None = None,
        batch: list[dict] | None = None,
    ) -> dict:
        """Execute a Graph GET request with bounded retries."""

        self._validate_graph_url(url)

        for attempt in range(MAX_RETRIES + 1):
            headers = (
                self._get_email_headers()
                if email_request
                else self._get_headers()
            )

            if email_request and page_size is not None:
                headers["Prefer"] += (
                    f", odata.maxpagesize={page_size}"
                )

            try:
                if batch is None:
                    response = httpx.get(
                        url, headers=headers, params=params, timeout=REQUEST_TIMEOUT,
                    )
                else:
                    response = httpx.post(
                        url, headers=headers, json={"requests": batch}, timeout=REQUEST_TIMEOUT,
                    )
            except httpx.TransportError:
                if attempt >= MAX_RETRIES:
                    raise

                time.sleep(2 ** attempt)
                continue

            if (
                response.status_code in RETRYABLE_STATUS_CODES
                and attempt < MAX_RETRIES
            ):
                time.sleep(
                    self._get_retry_delay(response, attempt)
                )
                continue

            response.raise_for_status()

            payload = response.json()

            if not isinstance(payload, dict):
                raise RuntimeError(
                    "Invalid Microsoft Graph response."
                )

            return payload

        raise RuntimeError(
            "Microsoft Graph retry limit exceeded."
        )

    def _get_email_page(
        self,
        url: str,
        params: dict | None = None,
        page_size: int | None = None,
    ) -> dict:
        """Retrieve one page of Outlook messages."""

        payload = self._request_json(
            url,
            params=params,
            email_request=True,
            page_size=page_size,
        )

        if not isinstance(payload.get("value"), list):
            raise RuntimeError(
                "Invalid Microsoft Graph email response."
            )

        return payload

    def get_user_profile(self) -> dict:
        """Retrieve the authenticated Microsoft user's profile."""

        return self._request_json(
            f"{self.base_url}/me",
            params={
                "$select": (
                    "id,displayName,mail,userPrincipalName"
                ),
            },
        )

    def get_folder_metadata(self, folder: str) -> dict:
        return self._request_json(
            f"{self.base_url}/me/mailFolders/{quote(folder, safe='')}",
            params={"$select": "id,parentFolderId,displayName"},
            email_request=True,
        )

    def get_message_metadata_batch(self, message_ids: list[str]) -> dict[str, tuple[int, dict]]:
        """Look up primary-mailbox message locations without requesting bodies."""
        requests = [
            {
                "id": str(index), "method": "GET",
                "url": f"/me/messages/{quote(message_id, safe='')}?$select=id,parentFolderId",
                "headers": {"Prefer": 'IdType="ImmutableId"'},
            }
            for index, message_id in enumerate(message_ids)
        ]
        payload = self._request_json(f"{self.base_url}/$batch", batch=requests)
        responses = payload.get("responses")
        if not isinstance(responses, list):
            raise RuntimeError("Invalid Microsoft Graph batch response.")
        indexed = {}
        duplicates = set()
        for item in responses:
            if isinstance(item, dict) and isinstance(item.get("id"), str):
                key = item["id"]
                if key in indexed:
                    duplicates.add(key)
                indexed[key] = item
        return {
            message_id: (item["status"], item["body"])
            for index, message_id in enumerate(message_ids)
            if str(index) not in duplicates
            and (item := indexed.get(str(index)))
            and type(item.get("status")) is int and isinstance(item.get("body"), dict)
        }

    def get_message_metadata(self, message_id: str) -> dict:
        return self._request_json(
            f"{self.base_url}/me/messages/{quote(message_id, safe='')}",
            params={"$select": "id,parentFolderId,toRecipients"}, email_request=True,
        )

    def get_inbox_message(self, message_id: str) -> dict:
        """Hydrate only a confirmed Inbox candidate."""
        return self._request_json(
            f"{self.base_url}/me/mailFolders/inbox/messages/{quote(message_id, safe='')}",
            params={"$select": ",".join((*EMAIL_SELECT_FIELDS, "parentFolderId"))},
            email_request=True,
        )

    def get_latest_emails(
        self,
        limit: int = 5,
        page_size: int = DEFAULT_PAGE_SIZE,
    ) -> list[dict]:
        """Retrieve Outlook messages across response pages."""

        if limit < 1:
            raise ValueError(
                "Email limit must be positive."
            )

        if not 1 <= page_size <= 1000:
            raise ValueError(
                "Page size must be between 1 and 1000."
            )

        url = (
            f"{self.base_url}/me/mailFolders/inbox/messages"
        )

        params = {
            "$top": min(limit, page_size),
            "$orderby": "receivedDateTime desc",
            "$select": ",".join(EMAIL_SELECT_FIELDS),
        }

        emails = []
        seen_message_ids = set()
        visited_urls = set()

        while url and len(emails) < limit:
            if url in visited_urls:
                raise RuntimeError(
                    "Repeated Microsoft Graph continuation URL."
                )

            visited_urls.add(url)

            payload = self._get_email_page(
                url,
                params=params,
            )

            for email in payload["value"]:
                message_id = email.get("id")

                if not message_id:
                    raise RuntimeError(
                        "Microsoft Graph message ID missing."
                    )

                if message_id not in seen_message_ids:
                    seen_message_ids.add(message_id)
                    emails.append(email)

                if len(emails) >= limit:
                    break

            url = payload.get("@odata.nextLink")
            params = None

        return emails

    def _collect_delta_changes(
        self,
        url: str,
        params: dict | None = None,
        page_size: int = DEFAULT_PAGE_SIZE,
    ) -> tuple[list[dict], str]:
        """Collect all delta pages and the final delta link."""

        if not 1 <= page_size <= 1000:
            raise ValueError(
                "Page size must be between 1 and 1000."
            )

        changes = []
        visited_urls = set()
        self.delta_pages_processed = 0

        while True:
            if url in visited_urls:
                raise RuntimeError(
                    "Repeated Microsoft Graph delta URL."
                )

            visited_urls.add(url)

            try:
                payload = self._get_email_page(
                    url,
                    params=params,
                    page_size=page_size,
                )
            except httpx.HTTPStatusError as error:
                if error.response.status_code == 410:
                    raise DeltaSyncExpiredError(
                        "Microsoft Graph delta state expired. "
                        "A new initial synchronization is required."
                    ) from None

                raise

            for change in payload["value"]:
                if not change.get("id"):
                    raise RuntimeError(
                        "Microsoft Graph message ID missing."
                    )

                # A legacy delta token can still select body fields. Only the
                # identity and removal event leave the delta transport.
                event = {"id": change["id"]}
                if "@removed" in change:
                    event["@removed"] = change["@removed"]
                changes.append(event)
            self.delta_pages_processed += 1

            next_link = payload.get("@odata.nextLink")
            delta_link = payload.get("@odata.deltaLink")

            if next_link:
                url = next_link
                params = None
                continue

            if delta_link:
                self._validate_graph_url(delta_link)
                return changes, delta_link

            raise RuntimeError(
                "Microsoft Graph delta response contains "
                "no continuation or delta link."
            )

    def get_initial_delta(
        self,
        lookback_days: int = DEFAULT_LOOKBACK_DAYS,
        page_size: int = DEFAULT_PAGE_SIZE,
    ) -> tuple[list[dict], str]:
        """Retrieve the initial Inbox delta synchronization."""

        if lookback_days < 1:
            raise ValueError(
                "Lookback days must be positive."
            )

        cutoff = (
            datetime.now(timezone.utc)
            - timedelta(days=lookback_days)
        ).strftime("%Y-%m-%dT%H:%M:%SZ")

        url = (
            f"{self.base_url}"
            "/me/mailFolders/inbox/messages/delta"
        )

        params = {
            "$select": "id,parentFolderId",
            "$filter": f"receivedDateTime ge {cutoff}",
        }

        return self._collect_delta_changes(
            url,
            params=params,
            page_size=page_size,
        )

    def get_incremental_delta(
        self,
        delta_link: str,
        page_size: int = DEFAULT_PAGE_SIZE,
    ) -> tuple[list[dict], str]:
        """Retrieve Inbox changes since the previous synchronization."""

        if not delta_link:
            raise ValueError(
                "Microsoft Graph delta link is required."
            )

        return self._collect_delta_changes(
            delta_link,
            page_size=page_size,
        )
