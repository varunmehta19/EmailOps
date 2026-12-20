"""Verify Outlook message locations using authenticated, metadata-only reads."""

from dataclasses import dataclass
from itertools import batched

import httpx

from app.graph_client import MicrosoftGraphClient


@dataclass(frozen=True, slots=True)
class MessageLocation:
    state: str
    folder: str | None = None
    recipients: tuple[tuple[str, str], ...] = ()


UNKNOWN = MessageLocation("unverified")
DELETED = MessageLocation("deleted")
GRAPH_FAILURES = (httpx.HTTPError, RuntimeError, ValueError)
_DELETED_FOLDERS = ("deleteditems", "recoverableitemsdeletions")


def _item_missing(status: int, body: dict) -> bool:
    error = body.get("error")
    return status == 404 and isinstance(error, dict) and error.get("code") == "ErrorItemNotFound"


class OutlookMailbox:
    """Check immutable message IDs in the authenticated primary mailbox."""

    def __init__(self, graph: MicrosoftGraphClient, address: str):
        self.graph = graph
        self.address = address
        self._well_known: dict[str, dict] = {}

    def _folder_metadata(self, name: str) -> dict:
        if name not in self._well_known:
            folder = self.graph.get_folder_metadata(name)
            folder_id = folder.get("id")
            if not isinstance(folder_id, str) or not folder_id:
                raise RuntimeError("Graph did not identify a well-known Outlook folder.")
            self._well_known[name] = folder
        return self._well_known[name]

    def _folder_id(self, name: str) -> str:
        return self._folder_metadata(name)["id"]

    @property
    def inbox(self) -> str:
        return self._folder_id("inbox")

    def _classify(self, message_id: str, status: int, body: dict, folders: dict[str, str]) -> MessageLocation:
        if _item_missing(status, body):
            # An organization mailbox can move a message to a separate
            # Online Archive, changing its immutable ID in the primary store.
            return DELETED if self.graph.personal_mailbox else UNKNOWN
        parent = body.get("parentFolderId")
        if status != 200 or body.get("id") != message_id or not isinstance(parent, str) or not parent:
            return UNKNOWN
        try:
            if parent not in folders:
                self._classify_folder(parent, folders)
        except GRAPH_FAILURES:
            return UNKNOWN
        recipients = []
        entries = body.get("toRecipients")
        for entry in entries if isinstance(entries, list) else ():
            identity = entry.get("emailAddress") if isinstance(entry, dict) else None
            if isinstance(identity, dict):
                address, name = identity.get("address"), identity.get("name")
                if isinstance(address, str) and address.strip():
                    recipients.append((address.strip(), name.strip() if isinstance(name, str) else ""))
        return MessageLocation(folders[parent], parent, tuple(recipients))

    def _classify_folder(self, parent: str, folders: dict[str, str]) -> None:
        # Inbox is active. Follow other folders to the primary root to establish
        # that a folder move didn't land under Deleted Items.
        folders[self.inbox] = "active"
        if parent == self.inbox:
            return
        recoverable_root = None
        for name in _DELETED_FOLDERS:
            try:
                known = self._folder_metadata(name)
                folder_id = known["id"]
                folders[folder_id] = "deleted"
                if name == "recoverableitemsdeletions":
                    recoverable_root = known.get("parentFolderId")
                if parent == folder_id:
                    return
            except httpx.HTTPStatusError as error:
                if name != "recoverableitemsdeletions" or error.response.status_code != 404:
                    raise
                # Some mailbox types do not expose the recoverable folder.
                # Unknown locations still need a proven path to the active root.
        mailbox_root = self._folder_id("msgfolderroot")
        folders[mailbox_root] = "active"
        path = set()
        folder_id = parent
        while folder_id not in folders:
            if folder_id in path:
                raise RuntimeError("Graph mail folder ancestry contains a cycle.")
            path.add(folder_id)
            folder = self.graph.get_folder_metadata(folder_id)
            ancestor = folder.get("parentFolderId")
            if folder.get("id") != folder_id or not isinstance(ancestor, str) or not ancestor:
                raise RuntimeError("Graph mail folder ancestry could not be established.")
            # Graph can still resolve hard-deleted messages in the Purges
            # folder. Anchor the name to the verified Recoverable Items root.
            display_name = folder.get("displayName")
            if (ancestor == recoverable_root != mailbox_root and isinstance(display_name, str)
                    and display_name.strip().casefold() == "purges"):
                folders[folder_id] = "deleted"
                break
            folder_id = ancestor
        folders.update(dict.fromkeys(path, folders[folder_id]))

    def locate(self, message_id: str) -> MessageLocation:
        """Check an individual message again while its database row is locked."""
        try:
            body = self.graph.get_message_metadata(message_id)
        except httpx.HTTPStatusError as error:
            try:
                body = error.response.json()
            except ValueError:
                return UNKNOWN
            if isinstance(body, dict):
                return self._classify(message_id, error.response.status_code, body, {})
            return UNKNOWN
        except GRAPH_FAILURES:
            return UNKNOWN
        return self._classify(message_id, 200, body, {})

    def reconcile(self, message_ids: list[str]) -> dict[str, MessageLocation]:
        """Check stored IDs and delta candidates without enumerating mailbox folders."""
        locations = dict.fromkeys(message_ids, UNKNOWN)
        folders: dict[str, str] = {}
        for group in batched(message_ids, 20):
            try:
                batch = self.graph.get_message_metadata_batch(list(group))
            except GRAPH_FAILURES:
                break
            for message_id, (status, body) in batch.items():
                locations[message_id] = self._classify(message_id, status, body, folders)
            if any(status in {401, 403, 429, 503} for status, _ in batch.values()):
                break
        return locations
