class HttpConfig:
    MAX_ATTEMPTS = 3
    DEFAULT_RETRY_DELAY = 60
    TIMEOUT = 30
    REQUEST_DELAY = 2
    USER_AGENT = "Mozilla/5.0"


class SportsDBConfig:
    API_KEY = "123"
    BASE_URL = (
        f"https://www.thesportsdb.com/api/v1/json/{API_KEY}"
    )