"""Collector for betting odds provided by The Odds API."""

import re
import time
from datetime import datetime, timezone

import requests

from collectors.exceptions import (
    CollectorError,
    CollectorConfigurationError,
    CollectorNetworkError,
    CollectorTimeoutError,
    CollectorHTTPError,
    CollectorResponseError,
    RateLimitError,
    QuotaExhaustedError,
)
from collectors.retry import (
    get_retry_delay,
    parse_retry_after,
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

        self.quota_updated_at: datetime | None = None
        self.quota_is_stale: bool = True
        self.quota_exhausted: bool = False

    def _update_quota(self, headers) -> None:
        """Update quota attributes using valid response headers."""

        quota_mapping = {
            "x-requests-remaining": "requests_remaining",
            "x-requests-used": "requests_used",
            "x-requests-last": "last_request_cost",
        }

        self.quota_is_stale = True

        for header_name, attribute_name in quota_mapping.items():
            quota_value = self._parse_quota_header(
                headers.get(header_name)
            )

            if quota_value is None:
                continue

            setattr(self, attribute_name, quota_value)

            if attribute_name == "requests_remaining":
                self.quota_updated_at = datetime.now(timezone.utc)
                self.quota_is_stale = False
                self.quota_exhausted = quota_value == 0

    @staticmethod
    def _parse_quota_header(value: object) -> int | None:
        """Parse a non-negative integer quota header."""

        if not isinstance(value, str):
            return None

        value = value.strip()

        if not value.isascii() or not value.isdecimal():
            return None

        try:
            return int(value)

        except ValueError:
            return None

    def _mark_quota_stale(self) -> None:
        """Mark remaining quota information as stale."""

        self.quota_is_stale = True

    def _estimate_request_cost(
        self,
        is_free_endpoint: bool,
        params: dict,
    ) -> int:
        """Estimate quota cost for a supported API request."""

        if is_free_endpoint:
            return 0

        regions = params.get(
            "regions",
            OddsAPIConfig.DEFAULT_REGIONS,
        )

        markets = params.get(
            "markets",
            OddsAPIConfig.DEFAULT_MARKETS,
        )

        region_count = len(regions.split(","))
        market_count = len(markets.split(","))

        return region_count * market_count

    def _check_quota(
        self,
        is_free_endpoint: bool,
        estimated_cost: int,
    ) -> None:
        """Prevent billable requests when quota is insufficient."""

        if is_free_endpoint:
            return

        if self.quota_exhausted:
            raise QuotaExhaustedError(
                self.PROVIDER,
                "sports/odds",
                "API quota is exhausted",
            )

        if self.requests_remaining is None:
            return

        if self.requests_remaining < estimated_cost:
            raise QuotaExhaustedError(
                self.PROVIDER,
                "sports/odds",
                (
                    "Insufficient API quota: "
                    f"{self.requests_remaining} credits remaining, "
                    f"{estimated_cost} required"
                ),
            )

    @staticmethod
    def _extract_error_code(
        response: requests.Response,
    ) -> str | None:
        """Extract a recognized provider error code safely."""

        try:
            payload = response.json()

        except ValueError:
            return None

        if not isinstance(payload, dict):
            return None

        error_code = payload.get("error_code")

        if not isinstance(error_code, str):
            return None

        if error_code not in (
            "OUT_OF_USAGE_CREDITS",
            "EXCEEDED_FREQ_LIMIT",
        ):
            return None

        return error_code

    def _classify_http_error(
        self,
        status_code: int,
        error_code: str | None,
        safe_endpoint: str,
        retry_after: float | None,
        attempt: int,
    ) -> CollectorHTTPError:
        """Classify an HTTP error using provider error codes."""

        if error_code == "OUT_OF_USAGE_CREDITS":
            self.quota_exhausted = True

            if self.requests_remaining != 0:
                self._mark_quota_stale()

            return QuotaExhaustedError(
                self.PROVIDER,
                safe_endpoint,
                "API quota is exhausted",
                status_code=status_code,
                retry_after=retry_after,
                attempt=attempt,
            )

        if status_code == 429:
            return RateLimitError(
                self.PROVIDER,
                safe_endpoint,
                "API rate limit exceeded",
                status_code=status_code,
                retry_after=retry_after,
                attempt=attempt,
            )

        return CollectorHTTPError(
            self.PROVIDER,
            safe_endpoint,
            "Unexpected HTTP response",
            status_code=status_code,
            retry_after=retry_after,
            attempt=attempt,
        )

    def _can_retry_rate_limit(
        self,
        status_code: int,
        error_code: str | None,
        is_free_endpoint: bool,
        estimated_cost: int,
    ) -> bool:
        """Determine whether a rate limit permits a retry."""

        if status_code != 429:
            return False

        if error_code != "EXCEEDED_FREQ_LIMIT":
            return False

        if is_free_endpoint:
            return True

        if self.quota_exhausted:
            return False

        if self.quota_is_stale:
            return False

        if self.requests_remaining is None:
            return False

        return self.requests_remaining >= estimated_cost

    def _is_free_endpoint(self, endpoint: str) -> bool:
        """Validate an endpoint and determine its retry policy."""

        if endpoint == "sports":
            return True

        if (
            isinstance(endpoint, str)
            and re.fullmatch(
                r"sports/[a-z0-9_]+/odds",
                endpoint,
            )
        ):
            return False

        raise CollectorConfigurationError(
            self.PROVIDER,
            "request",
            "Unsupported Odds API endpoint",
        )

    def _request(
        self,
        endpoint: str,
        params: dict | None = None,
    ) -> list[dict]:
        """Execute an API request using endpoint-specific retry rules."""

        if (
            isinstance(HttpConfig.MAX_ATTEMPTS, bool)
            or not isinstance(HttpConfig.MAX_ATTEMPTS, int)
            or HttpConfig.MAX_ATTEMPTS < 1
        ):
            raise CollectorConfigurationError(
                self.PROVIDER,
                "configuration",
                "MAX_ATTEMPTS must be a positive integer",
            )

        is_free_endpoint = self._is_free_endpoint(endpoint)

        safe_endpoint = (
            "sports" if is_free_endpoint else "sports/odds"
        )
        request_params = dict(params or {})
        request_params["apiKey"] = self.api_key

        estimated_cost = self._estimate_request_cost(
            is_free_endpoint,
            request_params,
        )

        for attempt in range(1, HttpConfig.MAX_ATTEMPTS + 1):

            allow_rate_limit_retry = False

            self._check_quota(
                is_free_endpoint,
                estimated_cost,
            )

            self._mark_quota_stale()

            try:
                response = requests.get(
                    f"{OddsAPIConfig.BASE_URL}/{endpoint}",
                    params=request_params,
                    headers={
                        "User-Agent": HttpConfig.USER_AGENT,
                    },
                    timeout=HttpConfig.TIMEOUT,
                    allow_redirects=False,
                )

            except requests.Timeout:
                request_error = CollectorTimeoutError(
                    self.PROVIDER,
                    safe_endpoint,
                    "Request timed out",
                    attempt=attempt,
                )

            except requests.exceptions.SSLError:
                request_error = CollectorConfigurationError(
                    self.PROVIDER,
                    safe_endpoint,
                    "TLS connection verification failed",
                    attempt=attempt,
                )

            except (
                requests.exceptions.InvalidURL,
                requests.exceptions.InvalidSchema,
                requests.exceptions.MissingSchema,
                requests.exceptions.InvalidHeader,
            ):
                request_error = CollectorConfigurationError(
                    self.PROVIDER,
                    safe_endpoint,
                    "Invalid HTTP request configuration",
                    attempt=attempt,
                )

            except requests.ConnectionError:
                request_error = CollectorNetworkError(
                    self.PROVIDER,
                    safe_endpoint,
                    "Request communication failed",
                    attempt=attempt,
                )

            except requests.RequestException:
                request_error = CollectorError(
                    self.PROVIDER,
                    safe_endpoint,
                    "Non-retryable HTTP request failure",
                    attempt=attempt,
                )

            else:
                self._update_quota(response.headers)

                if 200 <= response.status_code < 300:
                    try:
                        return response.json()

                    except requests.exceptions.JSONDecodeError:
                        request_error = CollectorResponseError(
                            self.PROVIDER,
                            safe_endpoint,
                            "Invalid JSON response",
                            status_code=response.status_code,
                            attempt=attempt,
                        )

                else:
                    retry_after = parse_retry_after(
                        response.headers.get("Retry-After")
                    )

                    error_code = None

                    if 400 <= response.status_code < 500:
                        error_code = self._extract_error_code(
                            response
                        )

                    request_error = self._classify_http_error(
                        status_code=response.status_code,
                        error_code=error_code,
                        safe_endpoint=safe_endpoint,
                        retry_after=retry_after,
                        attempt=attempt,
                    )

                    allow_rate_limit_retry = (
                        self._can_retry_rate_limit(
                            status_code=response.status_code,
                            error_code=error_code,
                            is_free_endpoint=is_free_endpoint,
                            estimated_cost=estimated_cost,
                        )
                    )

            delay = get_retry_delay(
                request_error,
                attempt,
                allow_network_retry=is_free_endpoint,
                allow_server_retry=is_free_endpoint,
                allow_rate_limit_retry=allow_rate_limit_retry,
            )

            if delay is None:
                raise request_error

            print(
                f"{self.PROVIDER}: "
                f"attempt {attempt}/{HttpConfig.MAX_ATTEMPTS} failed. "
                f"Retrying in {delay:g} seconds..."
            )

            time.sleep(delay)

    def get_sports(self) -> list[dict]:
        """Collect the available sports catalog."""

        return self._request("sports")

    def get_odds(self, sport_key: str) -> list[dict]:
        """Collect betting odds for a selected sport."""

        if (
            not isinstance(sport_key, str)
            or not re.fullmatch(r"[a-z0-9_]+", sport_key)
        ):
            raise CollectorConfigurationError(
                self.PROVIDER,
                "sports/odds",
                "sport_key must contain only lowercase ASCII "
                "letters, digits, or underscores.",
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
