#!/usr/bin/env python3
"""lead_followup.py — original entry point, kept working.

The implementation now lives in the ``ghl_automation`` package
(``client.py``, ``followup.py``, ``cli.py``); this thin wrapper just
forwards to it so existing commands and documentation keep working:

    python3 lead_followup.py [--days N] [--tag NAME] [--dry-run] [--output PATH]

Setup: copy .env.example to .env and put your token + location ID in it.
"""

import sys

from ghl_automation.cli import run

if __name__ == "__main__":
    sys.exit(run())
