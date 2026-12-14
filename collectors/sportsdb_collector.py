"""Collector for sports data provided by TheSportsDB."""

import time

import requests

from collectors.exceptions import (
    CollectorError,
    CollectorConfigurationError,
    CollectorNetworkError,
    CollectorTimeoutError,
    CollectorHTTPError,
    CollectorResponseError,
    RateLimitError,
)
from collectors.retry import (
    get_retry_delay,
    parse_retry_after,
)
from config.settings import HttpConfig, SportsDBConfig


class SportsDBCollector:
    """Collect league and event data from TheSportsDB."""

    PROVIDER = "SportsDB"

    def _request(
        self,
        endpoint: str,
        params: dict | None = None,
    ) -> dict:
        """Execute an API request using the shared retry policy."""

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

        if endpoint not in (
            "all_leagues.php",
            "eventsnextleague.php",
        ):
            raise CollectorConfigurationError(
                self.PROVIDER,
                "request",
                "Unsupported SportsDB endpoint",
            )

        for attempt in range(1, HttpConfig.MAX_ATTEMPTS + 1):

            try:
                response = requests.get(
                    f"{SportsDBConfig.BASE_URL}/{endpoint}",
                    params=params,
                    headers={
                        "User-Agent": HttpConfig.USER_AGENT,
                    },
                    timeout=HttpConfig.TIMEOUT,
                    allow_redirects=False,
                )

            except requests.Timeout:
                request_error = CollectorTimeoutError(
                    self.PROVIDER,
                    endpoint,
                    "Request timed out",
                    attempt=attempt,
                )

            except requests.exceptions.SSLError:
                request_error = CollectorConfigurationError(
                    self.PROVIDER,
                    endpoint,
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
                    endpoint,
                    "Invalid HTTP request configuration",
                    attempt=attempt,
                )

            except requests.ConnectionError:
                request_error = CollectorNetworkError(
                    self.PROVIDER,
                    endpoint,
                    "Request communication failed",
                    attempt=attempt,
                )

            except requests.RequestException:
                request_error = CollectorError(
                    self.PROVIDER,
                    endpoint,
                    "Non-retryable HTTP request failure",
                    attempt=attempt,
                )

            else:
                if 200 <= response.status_code < 300:
                    try:
                        return response.json()

                    except requests.exceptions.JSONDecodeError:
                        request_error = CollectorResponseError(
                            self.PROVIDER,
                            endpoint,
                            "Invalid JSON response",
                            status_code=response.status_code,
                            attempt=attempt,
                        )

                else:
                    retry_after = parse_retry_after(
                        response.headers.get("Retry-After")
                    )

                    if response.status_code == 429:
                        request_error = RateLimitError(
                            self.PROVIDER,
                            endpoint,
                            "Rate limit reached",
                            status_code=429,
                            retry_after=retry_after,
                            attempt=attempt,
                        )

                    else:
                        request_error = CollectorHTTPError(
                            self.PROVIDER,
                            endpoint,
                            "Unsuccessful HTTP response",
                            status_code=response.status_code,
                            retry_after=retry_after,
                            attempt=attempt,
                        )

            delay = get_retry_delay(request_error, attempt)

            if delay is None:
                raise request_error

            print(
                f"{self.PROVIDER}: "
                f"attempt {attempt}/{HttpConfig.MAX_ATTEMPTS} failed. "
                f"Retrying in {delay:g} seconds..."
            )

            time.sleep(delay)

    def get_leagues(self) -> list[dict]:
        """Collect the available league catalog."""

        data = self._request("all_leagues.php")

        return data["leagues"]

    def get_matches(self, league_id: str) -> list[dict]:
        """Collect upcoming events for a given league."""

        data = self._request(
            "eventsnextleague.php",
            params={"id": league_id},
        )

        return data.get("events") or []
