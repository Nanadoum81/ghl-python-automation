# HighLevel Automation, Rebuilt in Raw Python

A HighLevel workflow does its work with clicks. This project does the same
job with code — the core skill of a Forward Deployed Engineer: take what a
platform does, and rebuild it against the API so you control every step.

**The automation:** HighLevel's "new lead" follow-up logic.
**The rebuild:** `lead_followup.py` connects to the HighLevel API, pulls a
location's contacts page by page, finds new leads nobody has followed up
with yet, and writes them to a CSV report.

## How the workflow maps to code

| HighLevel workflow piece | In this script |
|---|---|
| Trigger: "new contact created" | Filter: created in the last 7 days |
| Condition: "not contacted yet" | Filter: no `followed-up` tag |
| Action: "add to a list / notify" | Writes `followup_report.csv` + prints a summary |
| Runs inside HighLevel | Runs anywhere Python runs — laptop, server, schedule |

## Run it

1. Install Python 3 (python.org) — check with `python3 --version`
2. Install the one dependency: `pip install -r requirements.txt`
3. Get an API token: in HighLevel, open the location →
   **Settings → Private Integrations → Create** → enable the
   **View Contacts** scope → copy the token it gives you.
4. Copy `.env.example` to `.env` and paste in the token and the location ID
   (location ID: **Settings → Business Profile**, or the ID in the location's URL).
5. Run: `python3 lead_followup.py`
6. Open `followup_report.csv` — those are the new leads waiting on follow-up.

The token is a secret. It lives only in `.env`, which `.gitignore` keeps out
of GitHub. Never paste a real token into code or into the repo.

## Sample run (example output)

```text
$ python3 lead_followup.py
Pulling contacts for location <location-id> ...
  132 contacts total
  6 new leads with no follow-up tag (last 7 days)
Report written to followup_report.csv
```

`followup_report.csv` holds one row per lead: name, phone, email, created date.
Optional: `python3 lead_followup.py --days 30` widens the "new lead" window.

## What to learn from each part (read it in this order)

- `load_env()` — how programs read configuration and secrets without hardcoding them.
- `get_contacts()` — the shape of almost every API job: headers with a token,
  a GET request, checking the status code, reading JSON, following pagination.
- `is_new_lead()` — business logic as a small function you can test on its own.
- `main()` — the conductor: load config, get data, filter it, write the result.
- The `401` check — real integrations fail; handling the failure *is* the job.

## The GitHub part

```bash
git init
git add .
git commit -m "Rebuild HighLevel new-lead follow-up as a raw Python API script"
```
Then create a public repo on github.com named `ghl-python-automation`,
and push:
```bash
git remote add origin https://github.com/<your-username>/ghl-python-automation.git
git branch -M main
git push -u origin main
```

## Next exercises (in order)
1. Change `DAYS_BACK` to 1 and run it — feel how one constant changes behavior.
2. Add a column to the report: the contact's source.
3. Make it write the `followed-up` tag back through the API after reporting
   (that is a POST — the first write operation).
4. Schedule it daily. That is the moment it becomes a real automation.
