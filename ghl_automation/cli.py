"""Command-line entry point.

Usage:
    python3 -m ghl_automation.cli [--days N] [--tag NAME] [--dry-run]
                                  [--output PATH]
    python3 lead_followup.py ...                          (same thing)

A normal run reports the new leads AND writes the follow-up tag back to
each of them through the API. ``--dry-run`` prints what would be tagged
and makes no write calls.

Exit codes: 0 on success, 1 on a configuration or API failure.
"""

from __future__ import annotations

import argparse
import logging
import sys
from typing import Optional, Sequence

from .client import GHLAutomationError, HighLevelClient
from .config import Config
from .followup import DEFAULT_TAG, apply_followup_tag, find_new_leads, write_report

logger = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lead_followup",
        description=(
            "Find new HighLevel leads that nobody has followed up with "
            "yet, write them to a CSV report, and tag them in HighLevel."
        ),
    )
    parser.add_argument(
        "--days",
        type=int,
        default=7,
        help="'new lead' window in days (default: 7)",
    )
    parser.add_argument(
        "--tag",
        default=DEFAULT_TAG,
        help="follow-up tag to check for and write back (default: %(default)s)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print what would be tagged; make no write calls to the API",
    )
    parser.add_argument(
        "--output",
        default="followup_report.csv",
        help="where to write the CSV report (default: followup_report.csv)",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="log at DEBUG level instead of INFO",
    )
    return parser


def run(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )
    try:
        config = Config.from_env()
        client = HighLevelClient(config.token)
        contacts = client.list_contacts(config.location_id)
        leads = find_new_leads(contacts, days=args.days, tag=args.tag)
        write_report(leads, args.output)
        summary = apply_followup_tag(
            client, leads, tag=args.tag, dry_run=args.dry_run
        )
    except GHLAutomationError as exc:
        logger.error("%s", exc)
        return 1
    logger.info(
        "Done: %d contacts scanned, %d new leads in %s; "
        "tagged %d, skipped %d, failed %d%s",
        len(contacts),
        len(leads),
        args.output,
        summary.tagged,
        summary.skipped,
        summary.failed_count,
        " (dry-run)" if args.dry_run else "",
    )
    return 0


def main() -> None:
    sys.exit(run())


if __name__ == "__main__":
    main()
