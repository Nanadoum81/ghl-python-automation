"""The follow-up business logic.

A "new lead" is a contact created within the last N days that does not
carry the follow-up tag yet — the same rule the original HighLevel
workflow encodes with a trigger, a condition and an action.
"""

from __future__ import annotations

import csv
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable, List, Optional

logger = logging.getLogger(__name__)

DEFAULT_TAG = "followed-up"
REPORT_FIELDS = ["name", "phone", "email", "created", "source"]


def contact_tags(contact: dict) -> List[str]:
    """The contact's tags, lowercased for comparison."""
    return [str(t).lower() for t in contact.get("tags", [])]


def parse_created(contact: dict) -> Optional[datetime]:
    """Parse the contact's dateAdded into an aware datetime, or None."""
    raw = contact.get("dateAdded") or ""
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        logger.debug("Unparseable dateAdded %r on contact %s", raw, contact.get("id"))
        return None


def is_new_lead(contact: dict, cutoff: datetime, tag: str = DEFAULT_TAG) -> bool:
    """True if the contact was created at/after cutoff and lacks the tag."""
    if tag.lower() in contact_tags(contact):
        return False
    created = parse_created(contact)
    return created is not None and created >= cutoff


def find_new_leads(
    contacts: Iterable[dict],
    *,
    days: int = 7,
    tag: str = DEFAULT_TAG,
    now: Optional[datetime] = None,
) -> List[dict]:
    """Filter contacts down to the new leads waiting on follow-up."""
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)
    leads = [c for c in contacts if is_new_lead(c, cutoff, tag)]
    logger.info(
        "%d new leads without the %r tag in the last %d days", len(leads), tag, days
    )
    return leads


def contact_display_name(contact: dict) -> str:
    name = contact.get("contactName")
    if name:
        return name
    return f"{contact.get('firstName', '')} {contact.get('lastName', '')}".strip()


def write_report(leads: Iterable[dict], output_path: str) -> Path:
    """Write the follow-up list to a CSV report; returns the path written."""
    path = Path(output_path)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(REPORT_FIELDS)
        for c in leads:
            writer.writerow(
                [
                    contact_display_name(c),
                    c.get("phone", ""),
                    c.get("email", ""),
                    c.get("dateAdded", ""),
                    c.get("source", ""),
                ]
            )
    logger.info("Report written to %s", path)
    return path
