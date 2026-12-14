"""Shared HTTP retry and backoff decision logic."""

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from math import isfinite

from collectors.exceptions import (
    CollectorError,
    CollectorHTTPError,
    CollectorNetworkError,
    CollectorTimeoutError,
    QuotaExhaustedError,
)
from config.settings import HttpConfig


def parse_retry_after(
    value: str | None,
    *,
    now: datetime | None = None,
) -> float | None:
    """Parse Retry-After as delay seconds or an HTTP-date."""

    if not isinstance(value, str):
        return None

    value = value.strip()

    if not value:
        return None

    # Format 1: non-negative integer delay in seconds.
    if value.isascii() and value.isdecimal():
        return float(value)

    # Format 2: HTTP-date.
    try:
        retry_at = parsedate_to_datetime(value)

    except (ValueError, TypeError, OverflowError):
        return None

    if retry_at is None:
        return None

    if retry_at.tzinfo is None:
        retry_at = retry_at.replace(tzinfo=timezone.utc)

    if now is None:
        now = datetime.now(timezone.utc)

    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be timezone-aware.")

    delay = (retry_at - now).total_seconds()

    return max(0.0, delay)


def calculate_backoff(attempt: int) -> float:
    """Calculate bounded exponential backoff for a failed attempt."""

    if isinstance(attempt, bool) or not isinstance(attempt, int):
        raise TypeError("attempt must be an integer.")

    if attempt < 1:
        raise ValueError("attempt must be greater than or equal to 1.")

    delay = (
        HttpConfig.INITIAL_BACKOFF_DELAY
        * HttpConfig.BACKOFF_MULTIPLIER ** (attempt - 1)
    )

    return float(min(delay, HttpConfig.MAX_RETRY_DELAY))


def should_retry(
    error: CollectorError,
    attempt: int,
    *,
    allow_network_retry: bool = True,
    allow_server_retry: bool = True,
    allow_rate_limit_retry: bool = True,
) -> bool:
    """Determine whether a failed request is eligible for retry."""

    if isinstance(attempt, bool) or not isinstance(attempt, int):
        raise TypeError("attempt must be an integer.")

    if attempt < 1:
        raise ValueError("attempt must be greater than or equal to 1.")

    if not isinstance(error, CollectorError):
        raise TypeError("error must be a CollectorError.")

    if attempt >= HttpConfig.MAX_ATTEMPTS:
        return False

    if isinstance(error, QuotaExhaustedError):
        return False

    if isinstance(error, (CollectorNetworkError, CollectorTimeoutError)):
        return allow_network_retry

    if isinstance(error, CollectorHTTPError):
        if error.status_code == 429:
            return allow_rate_limit_retry

        if error.status_code in HttpConfig.RETRYABLE_HTTP_STATUSES:
            return allow_server_retry

    return False


def get_retry_delay(
    error: CollectorError,
    attempt: int,
    *,
    allow_network_retry: bool = True,
    allow_server_retry: bool = True,
    allow_rate_limit_retry: bool = True,
) -> float | None:
    """Return the retry delay, or None when retry is not permitted."""

    if not should_retry(
        error,
        attempt,
        allow_network_retry=allow_network_retry,
        allow_server_retry=allow_server_retry,
        allow_rate_limit_retry=allow_rate_limit_retry,
    ):
        return None

    retry_after = error.retry_after

    if retry_after is not None:
        if isfinite(retry_after) and retry_after >= 0:
            if retry_after > HttpConfig.MAX_RETRY_DELAY:
                return None

            return float(retry_after)

        if retry_after == float("inf"):
            return None

    if error.status_code == 429:
        if HttpConfig.DEFAULT_RETRY_DELAY > HttpConfig.MAX_RETRY_DELAY:
            return None

        return float(HttpConfig.DEFAULT_RETRY_DELAY)

    return calculate_backoff(attempt)
