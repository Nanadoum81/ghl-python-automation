"""ghl_automation — HighLevel new-lead follow-up, rebuilt as a Python package.

The original one-file script (``lead_followup.py``) grew into a package:

- :mod:`ghl_automation.config` — configuration from the environment only.
- :mod:`ghl_automation.client` — a HighLevel API client with pagination,
  retry/backoff, timeouts and typed errors.
- :mod:`ghl_automation.followup` — the follow-up business logic.
- :mod:`ghl_automation.cli` — the command-line entry point.
"""

from .client import (
    APIError,
    AuthenticationError,
    ConfigError,
    GHLAutomationError,
    HighLevelClient,
)
from .config import Config

__version__ = "2.0.0"

__all__ = [
    "APIError",
    "AuthenticationError",
    "Config",
    "ConfigError",
    "GHLAutomationError",
    "HighLevelClient",
    "__version__",
]
