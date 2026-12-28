"""Configuration for ghl_automation.

Values come from the process environment, optionally seeded by a local
``.env`` file (the format shown in ``.env.example``). Real environment
variables win over ``.env`` values. Nothing is hardcoded: if a required
value is missing, :meth:`Config.from_env` raises :class:`ConfigError`
with the names of what is missing.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Optional

from .client import ConfigError

logger = logging.getLogger(__name__)

REQUIRED_KEYS = ("GHL_TOKEN", "GHL_LOCATION_ID")


def _read_dotenv(path: Path) -> dict:
    """Parse a simple KEY=value .env file. Missing file -> empty dict."""
    values = {}
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
    return values


@dataclass(frozen=True)
class Config:
    """Runtime configuration for one follow-up run."""

    token: str
    location_id: str

    @classmethod
    def from_env(
        cls,
        environ: Optional[Mapping[str, str]] = None,
        dotenv_path: str = ".env",
    ) -> "Config":
        """Build a Config from the environment (and a .env file if present).

        Raises ConfigError listing every required key that is missing or
        still holds its .env.example placeholder value.
        """
        env = dict(_read_dotenv(Path(dotenv_path)))
        env.update(os.environ if environ is None else environ)

        missing = [
            key
            for key in REQUIRED_KEYS
            if not env.get(key) or env[key].startswith("paste-your-")
        ]
        if missing:
            raise ConfigError(
                "Missing required configuration: "
                + ", ".join(missing)
                + ". Copy .env.example to .env and fill in real values "
                "(see README)."
            )
        logger.debug("Configuration loaded for location %s", env["GHL_LOCATION_ID"])
        return cls(token=env["GHL_TOKEN"], location_id=env["GHL_LOCATION_ID"])
