"""End-to-end CLI tests with a faked HTTP session (no live API).

The key guarantee under test: --dry-run performs reads only — zero
write calls leave the process — while a normal run writes the tag back.
"""

from datetime import datetime, timedelta, timezone

from fakes import FakeResponse, FakeSession
from ghl_automation import cli
from ghl_automation.client import HighLevelClient
from ghl_automation.config import Config


def recent_contact():
    created = datetime.now(timezone.utc) - timedelta(days=1)
    return {
        "id": "lead-1",
        "contactName": "New Lead",
        "dateAdded": created.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
        "tags": [],
        "phone": "+16025550100",
        "email": "lead@example.com",
        "source": "Website",
    }


def wire(monkeypatch, session):
    class FakeConfig:
        @staticmethod
        def from_env():
            return Config(token="test-token", location_id="loc-1")

    monkeypatch.setattr(cli, "Config", FakeConfig)
    monkeypatch.setattr(
        cli,
        "HighLevelClient",
        lambda token: HighLevelClient(token, session=session, backoff_factor=0),
    )


def test_cli_dry_run_reads_only(monkeypatch, tmp_path):
    page = {"contacts": [recent_contact()], "meta": {}}
    session = FakeSession([FakeResponse(200, page)])
    wire(monkeypatch, session)
    output = tmp_path / "report.csv"
    assert cli.run(["--dry-run", "--output", str(output)]) == 0
    assert session.write_calls == []
    assert "New Lead" in output.read_text(encoding="utf-8")


def test_cli_normal_run_writes_tag_back(monkeypatch, tmp_path):
    page = {"contacts": [recent_contact()], "meta": {}}
    session = FakeSession(
        [FakeResponse(200, page), FakeResponse(200, {"succeeded": True})]
    )
    wire(monkeypatch, session)
    output = tmp_path / "report.csv"
    assert cli.run(["--output", str(output)]) == 0
    (write,) = session.write_calls
    assert write["method"] == "POST"
    assert write["url"].endswith("/contacts/lead-1/tags")
    assert write["json"] == {"tags": ["followed-up"]}
