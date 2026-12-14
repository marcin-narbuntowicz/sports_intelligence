
"""Collector for betting odds provided by The Odds API."""

import requests

from collectors.exceptions import (
    CollectorConfigurationError,
    CollectorNetworkError,
    CollectorTimeoutError,
    CollectorHTTPError,
    CollectorResponseError,
    RateLimitError,
)
from config.settings import HttpConfig, OddsAPIConfig


class OddsCollector:
    """Collect sports catalogs and betting odds."""

    PROVIDER = "Odds API"

    def __init__(self) -> None:
        """Initialize authentication and quota monitoring."""

        self.api_key = OddsAPIConfig.API_KEY

        if (
            not isinstance(self.api_key, str)
            or not self.api_key.strip()
        ):
            raise CollectorConfigurationError(
                self.PROVIDER,
                "configuration",
                "ODDS_API_KEY is missing or invalid. "
                "Please configure it in the .env file.",
            )

        self.requests_remaining: int | None = None
        self.requests_used: int | None = None
        self.last_request_cost: int | None = None

    def _update_quota(self, headers) -> None:
        """Update quota attributes using valid response headers."""

        quota_mapping = {
            "x-requests-remaining": "requests_remaining",
            "x-requests-used": "requests_used",
            "x-requests-last": "last_request_cost",
        }

        for header_name, attribute_name in quota_mapping.items():
            value = headers.get(header_name)

            if value is None:
                continue

            try:
                quota_value = int(value)

            except (ValueError, TypeError):
                continue

            if quota_value < 0:
                continue

            setattr(self, attribute_name, quota_value)

    def _request(
        self,
        endpoint: str,
        params: dict | None = None,
    ) -> list[dict]:
        """Execute an API request and classify expected failures."""

        request_params = dict(params or {})
        request_params["apiKey"] = self.api_key

        request_error = None

        try:
            response = requests.get(
                f"{OddsAPIConfig.BASE_URL}/{endpoint}",
                params=request_params,
                headers={
                    "User-Agent": HttpConfig.USER_AGENT,
                },
                timeout=HttpConfig.TIMEOUT,
            )

        except requests.Timeout:
            request_error = CollectorTimeoutError(
                self.PROVIDER,
                endpoint,
                "Request timed out",
                attempt=1,
            )

        except requests.RequestException:
            request_error = CollectorNetworkError(
                self.PROVIDER,
                endpoint,
                "Request communication failed",
                attempt=1,
            )

        if request_error is not None:
            raise request_error

        self._update_quota(response.headers)

        if response.status_code == 429:
            raise RateLimitError(
                self.PROVIDER,
                endpoint,
                "Rate limit reached",
                status_code=429,
                attempt=1,
            )

        if not 200 <= response.status_code < 300:
            raise CollectorHTTPError(
                self.PROVIDER,
                endpoint,
                "Unsuccessful HTTP response",
                status_code=response.status_code,
                attempt=1,
            )

        response_error = None

        try:
            return response.json()

        except requests.exceptions.JSONDecodeError:
            response_error = CollectorResponseError(
                self.PROVIDER,
                endpoint,
                "Invalid JSON response",
                status_code=response.status_code,
                attempt=1,
            )

        raise response_error

    def get_sports(self) -> list[dict]:
        """Collect the available sports catalog."""

        return self._request("sports")

    def get_odds(self, sport_key: str) -> list[dict]:
        """Collect betting odds for a selected sport."""

        if not isinstance(sport_key, str) or not sport_key.strip():
            raise CollectorConfigurationError(
                self.PROVIDER,
                "sports/odds",
                "sport_key must be a non-empty string.",
            )

        params = {
            "regions": OddsAPIConfig.DEFAULT_REGIONS,
            "markets": OddsAPIConfig.DEFAULT_MARKETS,
            "oddsFormat": OddsAPIConfig.DEFAULT_ODDS_FORMAT,
            "dateFormat": OddsAPIConfig.DEFAULT_DATE_FORMAT,
        }

        return self._request(
            f"sports/{sport_key}/odds",
            params=params,
        )
