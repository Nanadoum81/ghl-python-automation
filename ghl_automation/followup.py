"""The follow-up business logic.

A "new lead" is a contact created within the last N days that does not
carry the follow-up tag yet — the same rule the original HighLevel
workflow encodes with a trigger, a condition and an action.
"""

from __future__ import annotations

import csv
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable, List, Optional, Tuple

from .client import APIError, HighLevelClient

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


@dataclass
class TagSummary:
    """Outcome of a write-back pass over the new-lead list."""

    tagged: int = 0
    skipped: int = 0
    failed: List[Tuple[str, str]] = field(default_factory=list)  # (contact_id, error)
    dry_run: bool = False

    @property
    def failed_count(self) -> int:
        return len(self.failed)


def apply_followup_tag(
    client: HighLevelClient,
    leads: Iterable[dict],
    *,
    tag: str = DEFAULT_TAG,
    dry_run: bool = False,
) -> TagSummary:
    """Write the follow-up tag back to every lead through the API.

    - Contacts that already carry the tag are skipped (no API call).
    - With ``dry_run=True`` no write call is made at all; the summary
      counts what *would* be tagged.
    - A failure on one contact is recorded and the run continues —
      one bad record must not lose the follow-ups for everyone else.
    """
    summary = TagSummary(dry_run=dry_run)
    for contact in leads:
        contact_id = contact.get("id", "")
        if tag.lower() in contact_tags(contact):
            summary.skipped += 1
            logger.debug("Contact %s already has tag %r; skipping", contact_id, tag)
            continue
        if dry_run:
            summary.tagged += 1
            logger.info("[dry-run] would add tag %r to contact %s", tag, contact_id)
            continue
        try:
            client.add_tags(contact_id, [tag])
            summary.tagged += 1
            logger.debug("Tagged contact %s with %r", contact_id, tag)
        except APIError as exc:
            summary.failed.append((contact_id, str(exc)))
            logger.warning("Failed to tag contact %s: %s", contact_id, exc)
    logger.info(
        "Write-back %s: %d tagged, %d skipped, %d failed",
        "(dry-run) " if dry_run else "",
        summary.tagged,
        summary.skipped,
        summary.failed_count,
    )
    return summary
