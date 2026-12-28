"""Fake HTTP plumbing for tests — no live API is ever touched.

FakeSession stands in for requests.Session: it replays a scripted list
of responses (or exceptions) and records every call so tests can assert
on methods, URLs and bodies.
"""

import json


class FakeResponse:
    def __init__(self, status_code=200, payload=None, headers=None):
        self.status_code = status_code
        self._payload = payload if payload is not None else {}
        self.headers = headers or {}
        self.text = json.dumps(self._payload)
        self.content = self.text.encode("utf-8")

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self, scripted):
        self._scripted = list(scripted)
        self.calls = []

    def request(self, method, url, headers=None, params=None, json=None, timeout=None):
        self.calls.append(
            {"method": method, "url": url, "params": params, "json": json}
        )
        if not self._scripted:
            raise AssertionError(f"Unexpected extra request: {method} {url}")
        item = self._scripted.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    @property
    def write_calls(self):
        return [c for c in self.calls if c["method"] != "GET"]
