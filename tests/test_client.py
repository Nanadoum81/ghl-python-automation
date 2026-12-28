"""Client tests: pagination, retry/backoff, error typing, tag endpoint.

All HTTP is faked — these tests never touch the real HighLevel API.
"""

import pytest
import requests

from fakes import FakeResponse, FakeSession
from ghl_automation.client import (
    APIError,
    AuthenticationError,
    HighLevelClient,
)

PAGE_1 = {
    "contacts": [{"id": "c1", "contactName": "Lead One"}],
    "meta": {"nextPageUrl": "https://services.leadconnectorhq.com/contacts/?cursor=abc"},
}
PAGE_2 = {"contacts": [{"id": "c2", "contactName": "Lead Two"}], "meta": {}}


def make_client(session, **kwargs):
    kwargs.setdefault("backoff_factor", 0)  # no sleeping in tests
    return HighLevelClient("test-token", session=session, **kwargs)


def test_pagination_across_pages():
    session = FakeSession([FakeResponse(200, PAGE_1), FakeResponse(200, PAGE_2)])
    contacts = make_client(session).list_contacts("loc-1")
    assert [c["id"] for c in contacts] == ["c1", "c2"]
    assert len(session.calls) == 2
    # First call carries the query params; the next-page URL carries its own.
    assert session.calls[0]["params"] == {"locationId": "loc-1", "limit": 100}
    assert session.calls[1]["params"] is None
    assert session.calls[1]["url"].endswith("cursor=abc")


def test_retry_on_429_then_success():
    session = FakeSession(
        [FakeResponse(429, {"message": "rate limited"}), FakeResponse(200, PAGE_2)]
    )
    contacts = make_client(session).list_contacts("loc-1")
    assert [c["id"] for c in contacts] == ["c2"]
    assert len(session.calls) == 2


def test_retry_on_network_error_then_success():
    session = FakeSession(
        [requests.ConnectionError("boom"), FakeResponse(200, PAGE_2)]
    )
    contacts = make_client(session).list_contacts("loc-1")
    assert [c["id"] for c in contacts] == ["c2"]


def test_retries_exhausted_raise_api_error():
    session = FakeSession([FakeResponse(500, {})] * 3)
    client = make_client(session, max_retries=2)
    with pytest.raises(APIError) as excinfo:
        client.list_contacts("loc-1")
    assert excinfo.value.status_code == 500
    assert len(session.calls) == 3  # 1 initial + 2 retries


def test_auth_error_is_typed_and_not_retried():
    session = FakeSession([FakeResponse(401, {"message": "bad token"})])
    with pytest.raises(AuthenticationError):
        make_client(session).list_contacts("loc-1")
    assert len(session.calls) == 1


def test_add_tags_posts_to_contact_tags_endpoint():
    session = FakeSession([FakeResponse(200, {"succeeded": True})])
    make_client(session).add_tags("contact-9", ["followed-up"])
    (call,) = session.calls
    assert call["method"] == "POST"
    assert call["url"].endswith("/contacts/contact-9/tags")
    assert call["json"] == {"tags": ["followed-up"]}
