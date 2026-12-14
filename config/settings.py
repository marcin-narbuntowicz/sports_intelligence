import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


class HttpConfig:
    """Shared HTTP request and retry configuration."""

    MAX_ATTEMPTS = 3
    TIMEOUT = 30
    REQUEST_DELAY = 2
    USER_AGENT = "Mozilla/5.0"

    # Retry and backoff configuration
    DEFAULT_RETRY_DELAY = 60
    INITIAL_BACKOFF_DELAY = 2
    BACKOFF_MULTIPLIER = 2
    MAX_RETRY_DELAY = 120

    RETRYABLE_HTTP_STATUSES = frozenset({
        429,
        500,
        502,
        503,
        504,
    })


class SportsDBConfig:
    API_KEY = "123"
    BASE_URL = (
        f"https://www.thesportsdb.com/api/v1/json/{API_KEY}"
    )


class OddsAPIConfig:
    API_KEY = os.getenv("ODDS_API_KEY")
    BASE_URL = "https://api.the-odds-api.com/v4"

    DEFAULT_REGIONS = "eu"
    DEFAULT_MARKETS = "h2h"
    DEFAULT_ODDS_FORMAT = "decimal"
    DEFAULT_DATE_FORMAT = "iso"


class EventMatchingConfig:
    """Configuration for cross-provider event matching."""

    DEFAULT_TIMESTAMP_TOLERANCE_MINUTES = 15


class StorageConfig:
    """Configuration for local JSON data storage."""

    PROJECT_ROOT = Path(__file__).resolve().parents[1]

    DEFAULT_DIRECTORY = PROJECT_ROOT / "data"

    JSON_ENCODING = "utf-8"
    JSON_INDENT = 4
