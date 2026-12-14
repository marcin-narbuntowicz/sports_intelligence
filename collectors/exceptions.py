
"""Safe exception hierarchy for external API collectors."""


class CollectorError(Exception):
    """Base exception for collector-related failures."""

    def __init__(
        self,
        provider: str,
        endpoint: str,
        message: str,
        *,
        status_code: int | None = None,
        retry_after: float | None = None,
        attempt: int | None = None,
    ) -> None:
        self.provider = provider
        self.endpoint = endpoint
        self.message = message
        self.status_code = status_code
        self.retry_after = retry_after
        self.attempt = attempt

        details = [
            provider,
            endpoint,
            message,
        ]

        if status_code is not None:
            details.append(f"HTTP {status_code}")

        if retry_after is not None:
            details.append(f"Retry-After: {retry_after:g}s")

        if attempt is not None:
            details.append(f"Attempt: {attempt}")

        super().__init__(" | ".join(details))


class CollectorConfigurationError(CollectorError):
    """Raised when collector configuration is missing or invalid."""


class CollectorNetworkError(CollectorError):
    """Raised when a network communication failure occurs."""


class CollectorTimeoutError(CollectorError):
    """Raised when an external API request times out."""


class CollectorHTTPError(CollectorError):
    """Raised when an API returns an unsuccessful HTTP status."""


class CollectorResponseError(CollectorError):
    """Raised when an API response cannot be decoded or validated."""


class RateLimitError(CollectorHTTPError):
    """Raised when an API request encounters a rate limit."""


class QuotaExhaustedError(CollectorHTTPError):
    """Raised when an API quota is exhausted or insufficient."""
