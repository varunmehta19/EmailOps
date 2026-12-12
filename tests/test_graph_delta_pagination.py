"""The normal Outlook delta paths follow the full continuation chain."""

from types import SimpleNamespace

import httpx
import pytest

from app import graph_client
from app.graph_client import MicrosoftGraphClient


@pytest.mark.parametrize("initial", [True, False], ids=["initial", "incremental"])
def test_delta_fetches_all_pages_regardless_of_page_size(monkeypatch, initial):
    graph = MicrosoftGraphClient.__new__(MicrosoftGraphClient)
    graph.base_url = "https://graph.microsoft.com/v1.0"
    graph.auth = SimpleNamespace(get_access_token=lambda: "mock-graph-access-token")
    base = graph.base_url + "/me/mailFolders/inbox/messages/delta"
    first_delta = base + "?step=0"
    checkpoint = base + "?step=4"
    calls = []

    def respond(request):
        page = len(calls)
        calls.append(request.url)
        assert "odata.maxpagesize=2" in request.headers["Prefer"]
        if page == 0 and initial:
            assert request.url.params["$filter"].startswith("receivedDateTime ge ")
            assert request.url.params["$select"] == "id,parentFolderId"
        else:
            assert request.url.params["step"] == str(page)
        payload = {"value": [
            {"id": f"row-{2 * page}", "body": {"content": "Legacy token returned a body"}},
            {"id": f"row-{2 * page + 1}", "@removed": {"reason": "deleted"}},
        ]}
        if page < 3:
            payload["@odata.nextLink"] = base + f"?step={page + 1}"
        else:
            payload["@odata.deltaLink"] = checkpoint
        return httpx.Response(200, json=payload)

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        monkeypatch.setattr(graph_client.httpx, "get", client.get)
        if initial:
            records, saved = graph.get_initial_delta(page_size=2)
        else:
            records, saved = graph.get_incremental_delta(first_delta, page_size=2)
    assert [row["id"] for row in records] == [f"row-{i}" for i in range(8)]
    assert all("body" not in row for row in records)
    assert sum("@removed" in row for row in records) == 4
    assert graph.delta_pages_processed == len(calls) == 4
    assert saved == checkpoint


def test_reconciliation_uses_bounded_metadata_batches_and_immutable_ids(monkeypatch):
    import json
    from app.outlook_mailbox import OutlookMailbox

    graph = MicrosoftGraphClient.__new__(MicrosoftGraphClient)
    graph.base_url = "https://graph.microsoft.com/v1.0"
    graph.auth = SimpleNamespace(get_access_token=lambda: "mock-graph-access-token")
    counts = []

    def respond(request):
        if request.method == "GET":
            assert request.url.path.endswith("/mailFolders/inbox")
            return httpx.Response(200, json={"id": "inbox"})
        assert request.url.path.endswith("/$batch")
        entries = json.loads(request.content)["requests"]
        counts.append(len(entries))
        responses = []
        for entry in entries:
            assert entry["method"] == "GET" and entry["headers"]["Prefer"] == 'IdType="ImmutableId"'
            inner = httpx.URL(entry["url"])
            assert inner.params["$select"] == "id,parentFolderId"
            assert inner.path.startswith("/me/messages/")
            key = inner.path.rsplit("/", 1)[-1]
            responses.append({"id": entry["id"], "status": 200, "body": {"id": key, "parentFolderId": "inbox"}})
        return httpx.Response(200, json={"responses": responses[::-1]})

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        monkeypatch.setattr(graph_client.httpx, "get", client.get)
        monkeypatch.setattr(graph_client.httpx, "post", client.post)
        locations = OutlookMailbox(graph, "synthetic@example.invalid").reconcile([f"row-{i}" for i in range(43)])
    assert counts == [20, 20, 3]
    assert len(locations) == 43 and all(location.state == "active" for location in locations.values())
