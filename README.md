# HighLevel Automation, Rebuilt in Raw Python

## The problem

In HighLevel, the "new lead follow-up" workflow is point-and-click: when a
new contact comes in, someone has to notice it, work it, and mark it done.
Leads that nobody touches sit invisible until they go cold.

This project rebuilds that workflow as code against the HighLevel API, so
it can run anywhere, on a schedule, under version control:

1. Pull every contact in a location, page by page.
2. Find **new leads**: created in the last N days, not yet tagged
   `followed-up`.
3. Write them to a CSV report.
4. **Write the `followed-up` tag back** to each lead through the API, so
   the next run (and everyone looking at the CRM) sees they were worked.

It started as a single script (`lead_followup.py`, still the entry point)
and was restructured into a package with a real API client, typed errors,
tests, and a dry-run mode — because a tool that writes to a production CRM
has to be safe to run.

## Architecture

```text
lead_followup.py            thin entry point (backwards compatible)
        |
ghl_automation/cli.py       argparse flags, logging setup, exit codes
        |
        +-- config.py       Config.from_env(): env vars + .env file,
        |                   nothing hardcoded, ConfigError if missing
        |
        +-- followup.py     find_new_leads()  -> the business rule
        |                   write_report()    -> CSV
        |                   apply_followup_tag() -> write-back + summary
        |
        +-- client.py       HighLevelClient: auth, pagination,
                            retry/backoff, timeouts, typed errors
                                    |
                            HighLevel API (services.leadconnectorhq.com)
```

## Design decisions

- **Retry with exponential backoff (429 / 5xx / network errors).** CRM
  APIs rate-limit and occasionally return transient 5xx. Retrying those —
  honouring `Retry-After` when the API sends one — turns a flaky run into
  a completed run. Auth failures (401/403) are *not* retried: no amount of
  retrying fixes a bad token, so they raise `AuthenticationError`
  immediately. Anything else that survives all retries raises `APIError`
  with the status code attached.
- **Dry-run mode.** `--dry-run` performs every read and prints exactly
  which contacts would be tagged, but makes zero write calls. It is the
  safe way to point the tool at a new location for the first time, and it
  is covered by a test that asserts no non-GET request ever leaves the
  process.
- **Idempotency.** HighLevel tag adds are additive: adding a tag a contact
  already has is a no-op. The tool also checks before writing and counts
  already-tagged contacts as *skipped*, so re-running after a partial
  failure is safe and converges.
- **Per-contact failure isolation.** One contact failing to tag is
  recorded in the summary and the run continues. The final counts —
  tagged / skipped / failed — always print, so a partial failure is
  visible instead of silent.
- **Configuration from the environment only.** Token and location ID come
  from env vars or a local `.env` file; real env vars win. Missing values
  fail fast with a `ConfigError` naming what is missing. The token never
  appears in code, logs, or the repo (`.env` is gitignored).
- **Logging, not prints.** The package logs through the `logging` module;
  `-v` raises it to DEBUG. Exit code is 0 on success, 1 on a config or
  API failure, so the tool composes with schedulers and shell scripts.

## Setup

1. Python 3.9+ — check with `python3 --version`.
2. Install the runtime dependency:
   `pip install -r requirements.txt`
3. Create an API token: in HighLevel, open the location →
   **Settings → Private Integrations → Create** → enable the
   **View Contacts** scope (reads) and the **Edit Contacts** scope
   (tag write-back) → copy the token.
4. Copy `.env.example` to `.env` and fill in the token and the location
   ID (location ID: **Settings → Business Profile**, or the ID in the
   location's URL).

## Usage

```bash
python3 lead_followup.py                      # report + tag, last 7 days
python3 lead_followup.py --days 30            # widen the "new lead" window
python3 lead_followup.py --tag needs-call     # use a different tag
python3 lead_followup.py --dry-run            # show what WOULD be tagged
python3 lead_followup.py --output leads.csv   # report path (default: followup_report.csv)
python3 lead_followup.py -v                   # debug logging
```

## Sample run

Real output format (from a run against a mocked API with 4 contacts, 2 of
them new leads):

```text
$ python3 lead_followup.py --days 7
INFO ghl_automation.client: Fetched 4 contacts for location <location-id>
INFO ghl_automation.followup: 2 new leads without the 'followed-up' tag in the last 7 days
INFO ghl_automation.followup: Report written to followup_report.csv
INFO ghl_automation.followup: Write-back: 2 tagged, 0 skipped, 0 failed
INFO ghl_automation.cli: Done: 4 contacts scanned, 2 new leads in followup_report.csv; tagged 2, skipped 0, failed 0
```

```text
$ python3 lead_followup.py --days 7 --dry-run
INFO ghl_automation.followup: [dry-run] would add tag 'followed-up' to contact c1
INFO ghl_automation.followup: [dry-run] would add tag 'followed-up' to contact c2
INFO ghl_automation.followup: Write-back (dry-run): 2 tagged, 0 skipped, 0 failed
```

`followup_report.csv` holds one row per lead: name, phone, email, created
date, source.

## How the workflow maps to code

| HighLevel workflow piece | In this project |
|---|---|
| Trigger: "new contact created" | Filter: created within the last N days |
| Condition: "not contacted yet" | Filter: no `followed-up` tag |
| Action: "add to a list / notify" | CSV report |
| Action: "mark as worked" | `POST /contacts/{id}/tags` write-back |
| Runs inside HighLevel | Runs anywhere Python runs — laptop, server, cron |

## Testing

The test suite mocks all HTTP — it never touches the live API:

```bash
pip install pytest
python3 -m pytest
```

13 tests cover: pagination across pages, retry on 429 then success, retry
on network error, retries exhausted raising `APIError`, 401 raising
`AuthenticationError` without retrying, the tag endpoint's method/URL/body,
lead filtering by age and tag, write-back success, write-back partial
failure (run continues), already-tagged contacts skipped without a call,
and the dry-run guarantee (zero write calls) at both the logic level and
end-to-end through the CLI.

## Scope — what this is and isn't

This is a focused automation, not a general HighLevel SDK. It reads
contacts from one location and writes one tag back. It does not create
opportunities, send messages, or manage workflows — those are roadmap
items, not hidden features.

## Roadmap

1. Optional opportunity creation for each new lead.
2. A summary notification (email or webhook) at the end of a run.
3. Multiple locations per run.
4. Schedule it daily — that is the moment it becomes a real automation.
