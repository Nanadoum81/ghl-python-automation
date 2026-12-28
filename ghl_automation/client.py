"""HTTP client for the HighLevel (LeadConnector) API.

Responsibilities:

- Bearer-token auth from configuration (never hardcoded).
- Pagination over the contacts endpoint.
- Retry with exponential backoff for transient failures — HTTP 429 and
  5xx, plus network errors — honouring ``Retry-After`` when sent.
- Timeouts on every request.
- Translation of HTTP failures into typed errors callers can handle:
  :class:`AuthenticationError` for 401/403 (retrying cannot help),
  :class:`APIError` for everything else, including exhausted retries.
"""

from __future__ import annotations

import logging
import time
from typing import Any, Iterator, List, Optional, Sequence

import requests

logger = logging.getLogger(__name__)

API_BASE = "https://services.leadconnectorhq.com"
API_VERSION = "2021-07-28"  # HighLevel requires a Version header
RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})
MAX_RETRY_AFTER = 60.0  # never sleep longer than this on Retry-After


class GHLAutomationError(Exception):
    """Base class for every error this package raises deliberately."""


class ConfigError(GHLAutomationError):
    """Required configuration is missing or invalid."""


class APIError(GHLAutomationError):
    """The API returned an error, or the request never succeeded."""

    def __init__(
        self,
        message: str,
        *,
        status_code: Optional[int] = None,
        body: Optional[str] = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.body = body


class AuthenticationError(APIError):
    """The token was rejected (401/403). Fix the token; do not retry."""


class HighLevelClient:
    """A small, testable client for the parts of the API this tool uses."""

    def __init__(
        self,
        token: str,
        *,
        base_url: str = API_BASE,
        timeout: float = 30.0,
        max_retries: int = 4,
        backoff_factor: float = 0.5,
        session: Optional[requests.Session] = None,
    ) -> None:
        if not token:
            raise ConfigError("HighLevelClient requires a non-empty API token.")
        self._token = token
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._max_retries = max_retries
        self._backoff_factor = backoff_factor
        self._session = session if session is not None else requests.Session()

    # -- low-level request with retry ------------------------------------

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self._token}",
            "Version": API_VERSION,
            "Accept": "application/json",
        }

    def _sleep_before_retry(self, attempt: int, response: Optional[requests.Response]) -> None:
        delay = self._backoff_factor * (2 ** attempt)
        if response is not None:
            retry_after = response.headers.get("Retry-After")
            if retry_after:
                try:
                    delay = min(float(retry_after), MAX_RETRY_AFTER)
                except ValueError:
                    pass  # not a number of seconds; keep the backoff delay
        if delay > 0:
            logger.debug("Retrying in %.1fs (attempt %d)", delay, attempt + 2)
            time.sleep(delay)

    def _request(
        self,
        method: str,
        url: str,
        *,
        params: Optional[dict] = None,
        json_body: Optional[dict] = None,
    ) -> dict:
        """Perform one API request, retrying transient failures.

        Returns the decoded JSON body ({} for an empty body). Raises
        AuthenticationError on 401/403 and APIError on any other failure
        that survives all retries.
        """
        last_error: Optional[APIError] = None
        for attempt in range(self._max_retries + 1):
            response = None
            try:
                response = self._session.request(
                    method,
                    url,
                    headers=self._headers(),
                    params=params,
                    json=json_body,
                    timeout=self._timeout,
                )
            except requests.RequestException as exc:
                last_error = APIError(f"{method} {url} failed: {exc}")
                logger.warning("%s %s network error: %s", method, url, exc)
                self._sleep_before_retry(attempt, None)
                continue

            if response.status_code < 400:
                if not response.content:
                    return {}
                return response.json()

            body = response.text[:500] if response.text else None
            if response.status_code in (401, 403):
                raise AuthenticationError(
                    f"{method} {url} rejected the token "
                    f"(HTTP {response.status_code}). Check the Private "
                    "Integration token and its scopes.",
                    status_code=response.status_code,
                    body=body,
                )
            if response.status_code in RETRYABLE_STATUS:
                last_error = APIError(
                    f"{method} {url} returned HTTP {response.status_code}",
                    status_code=response.status_code,
                    body=body,
                )
                logger.warning(
                    "%s %s -> HTTP %d (attempt %d of %d)",
                    method, url, response.status_code, attempt + 1, self._max_retries + 1,
                )
                self._sleep_before_retry(attempt, response)
                continue
            raise APIError(
                f"{method} {url} returned HTTP {response.status_code}",
                status_code=response.status_code,
                body=body,
            )

        assert last_error is not None  # the loop always sets it before exhausting
        raise APIError(
            f"{method} {url} failed after {self._max_retries + 1} attempts: {last_error}",
            status_code=last_error.status_code,
            body=last_error.body,
        )

    # -- contacts ---------------------------------------------------------

    def iter_contacts(self, location_id: str, *, limit: int = 100) -> Iterator[dict]:
        """Yield every contact in a location, following pagination."""
        url: Optional[str] = f"{self._base_url}/contacts/"
        params: Optional[dict] = {"locationId": location_id, "limit": limit}
        page = 0
        while url:
            page += 1
            data = self._request("GET", url, params=params)
            contacts = data.get("contacts", [])
            logger.debug("Contacts page %d: %d records", page, len(contacts))
            yield from contacts
            # The next-page URL already carries its own parameters.
            url = data.get("meta", {}).get("nextPageUrl")
            params = None

    def list_contacts(self, location_id: str) -> List[dict]:
        """Return every contact in a location as a list."""
        contacts = list(self.iter_contacts(location_id))
        logger.info("Fetched %d contacts for location %s", len(contacts), location_id)
        return contacts

    def add_tags(self, contact_id: str, tags: Sequence[str]) -> dict:
        """Add tags to one contact: POST /contacts/{id}/tags.

        HighLevel tag adds are additive and idempotent — adding a tag the
        contact already has is a no-op — so retrying a failed add is safe.
        """
        url = f"{self._base_url}/contacts/{contact_id}/tags"
        logger.debug("Adding tags %s to contact %s", list(tags), contact_id)
        return self._request("POST", url, json_body={"tags": list(tags)})
