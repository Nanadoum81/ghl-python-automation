"""Follow-up logic tests: lead filtering and tag write-back behaviour."""

from datetime import datetime, timedelta, timezone

from ghl_automation.client import APIError
from ghl_automation.followup import apply_followup_tag, find_new_leads

NOW = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)


def make_contact(contact_id, *, days_old, tags=()):
    created = (NOW - timedelta(days=days_old)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    return {
        "id": contact_id,
        "contactName": f"Lead {contact_id}",
        "dateAdded": created,
        "tags": list(tags),
        "phone": "+16025550100",
        "email": f"{contact_id}@example.com",
        "source": "Website",
    }


class StubClient:
    """Records add_tags calls; can be told to fail for specific contacts."""

    def __init__(self, fail_ids=()):
        self.calls = []
        self.fail_ids = set(fail_ids)

    def add_tags(self, contact_id, tags):
        self.calls.append((contact_id, list(tags)))
        if contact_id in self.fail_ids:
            raise APIError("simulated API failure", status_code=500)
        return {"succeeded": True}


def test_find_new_leads_filters_by_age_and_tag():
    contacts = [
        make_contact("recent-untagged", days_old=1),
        make_contact("recent-tagged", days_old=1, tags=["followed-up"]),
        make_contact("old-untagged", days_old=30),
        {"id": "bad-date", "dateAdded": "not-a-date", "tags": []},
    ]
    leads = find_new_leads(contacts, days=7, now=NOW)
    assert [c["id"] for c in leads] == ["recent-untagged"]


def test_write_back_tags_every_lead():
    leads = [make_contact("a", days_old=1), make_contact("b", days_old=2)]
    stub = StubClient()
    summary = apply_followup_tag(stub, leads)
    assert summary.tagged == 2
    assert summary.skipped == 0
    assert summary.failed == []
    assert stub.calls == [("a", ["followed-up"]), ("b", ["followed-up"])]


def test_write_back_partial_failure_does_not_abort():
    leads = [
        make_contact("a", days_old=1),
        make_contact("bad", days_old=1),
        make_contact("c", days_old=1),
    ]
    stub = StubClient(fail_ids={"bad"})
    summary = apply_followup_tag(stub, leads)
    assert summary.tagged == 2
    assert summary.failed_count == 1
    assert summary.failed[0][0] == "bad"
    # The contact after the failure was still processed.
    assert stub.calls[-1] == ("c", ["followed-up"])


def test_write_back_skips_already_tagged_without_calling():
    leads = [make_contact("a", days_old=1, tags=["Followed-Up"])]
    stub = StubClient()
    summary = apply_followup_tag(stub, leads)
    assert summary.skipped == 1
    assert summary.tagged == 0
    assert stub.calls == []


def test_dry_run_makes_zero_write_calls():
    leads = [make_contact("a", days_old=1), make_contact("b", days_old=1)]
    stub = StubClient()
    summary = apply_followup_tag(stub, leads, dry_run=True)
    assert stub.calls == []  # the guarantee: no write ever leaves the process
    assert summary.tagged == 2  # counts what WOULD be tagged
    assert summary.dry_run is True
