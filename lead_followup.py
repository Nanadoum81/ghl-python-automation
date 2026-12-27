"""
lead_followup.py — a HighLevel automation rebuilt in raw Python.

What the HighLevel workflow does (point and click):
    When a new lead comes in -> tag it -> create an opportunity -> notify.

What this script does (the same logic, in code):
    1. Connects to the HighLevel API with your Private Integration token.
    2. Pulls contacts from one location, page by page.
    3. Finds NEW LEADS: contacts created in the last N days that do not
       have the "followed-up" tag yet.
    4. Writes them to followup_report.csv and prints a summary.

Run it:  python3 lead_followup.py
Setup:   copy .env.example to .env and put your token + location ID in it.
"""

import csv
import os
import sys
from datetime import datetime, timedelta, timezone

import requests

API_BASE = "https://services.leadconnectorhq.com"
API_VERSION = "2021-07-28"          # HighLevel requires a version header
DAYS_BACK = 7                        # "new lead" = created in the last 7 days
FOLLOWED_UP_TAG = "followed-up"      # leads with this tag are skipped
REPORT_FILE = "followup_report.csv"


def load_env():
    """Read the token and location ID from a .env file (never hardcode secrets)."""
    env = {}
    if os.path.exists(".env"):
        with open(".env") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, value = line.split("=", 1)
                    env[key.strip()] = value.strip()
    return env


def get_contacts(token, location_id):
    """Pull every contact in the location, following pagination."""
    headers = {
        "Authorization": f"Bearer {token}",
        "Version": API_VERSION,
        "Accept": "application/json",
    }
    contacts = []
    url = f"{API_BASE}/contacts/"
    params = {"locationId": location_id, "limit": 100}

    while url:
        response = requests.get(url, headers=headers, params=params, timeout=30)
        if response.status_code == 401:
            sys.exit("401 Unauthorized: your token is missing, wrong, or expired. "
                     "Check the Private Integration token in your .env file.")
        response.raise_for_status()
        data = response.json()
        contacts.extend(data.get("contacts", []))
        # HighLevel returns a 'nextPageUrl' style cursor via meta in some plans;
        # if there is no next page, stop.
        url = data.get("meta", {}).get("nextPageUrl")
        params = None  # the next-page URL already carries its parameters
    return contacts


def is_new_lead(contact, cutoff):
    """A lead counts as new if it was created after the cutoff
    and nobody has tagged it as followed up yet."""
    tags = [t.lower() for t in contact.get("tags", [])]
    if FOLLOWED_UP_TAG in tags:
        return False
    created = contact.get("dateAdded") or ""
    try:
        created_dt = datetime.fromisoformat(created.replace("Z", "+00:00"))
    except ValueError:
        return False
    return created_dt >= cutoff


def main():
    env = load_env()
    token = env.get("GHL_TOKEN", "")
    location_id = env.get("GHL_LOCATION_ID", "")
    if not token or not location_id:
        sys.exit("Setup needed: copy .env.example to .env and fill in "
                 "GHL_TOKEN and GHL_LOCATION_ID first. The README shows how.")

    days_back = DAYS_BACK
    if "--days" in sys.argv:
        try:
            days_back = int(sys.argv[sys.argv.index("--days") + 1])
        except (IndexError, ValueError):
            sys.exit("Usage: python3 lead_followup.py [--days N]")
    cutoff = datetime.now(timezone.utc) - timedelta(days=days_back)
    print(f"Pulling contacts for location {location_id} ...")
    contacts = get_contacts(token, location_id)
    print(f"  {len(contacts)} contacts total")

    new_leads = [c for c in contacts if is_new_lead(c, cutoff)]
    print(f"  {len(new_leads)} new leads with no follow-up tag "
          f"(last {days_back} days)")

    with open(REPORT_FILE, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["name", "phone", "email", "created"])
        for c in new_leads:
            name = c.get("contactName") or f"{c.get('firstName','')} {c.get('lastName','')}".strip()
            writer.writerow([name, c.get("phone", ""), c.get("email", ""),
                             c.get("dateAdded", "")])
    print(f"Report written to {REPORT_FILE}")


if __name__ == "__main__":
    main()
