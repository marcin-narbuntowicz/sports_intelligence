import requests

from config.settings import HttpConfig, OddsAPIConfig


class OddsCollector:

    def __init__(self):
        self.api_key = OddsAPIConfig.API_KEY

        if not self.api_key or not self.api_key.strip():
            raise ValueError(
                "ODDS_API_KEY is missing. "
                "Please configure it in the .env file."
            )

        self.requests_remaining = None
        self.requests_used = None
        self.last_request_cost = None

    def _update_quota(self, headers):

        quota_mapping = {
                "x-requests-remaining": "requests_remaining",
                "x-requests-used": "requests_used",
                "x-requests-last": "last_request_cost"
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

    def _request(self, endpoint, params=None):

        request_params = dict(params or {})
        request_params["apiKey"] = self.api_key

        try:
            response = requests.get(
                f"{OddsAPIConfig.BASE_URL}/{endpoint}",
                params=request_params,
                headers={
                    "User-Agent": HttpConfig.USER_AGENT
                },
                timeout=HttpConfig.TIMEOUT
            )

        except requests.RequestException as error:
            raise requests.RequestException(
                f"Odds API request failed: "
                f"{type(error).__name__}"
            ) from None

        self._update_quota(response.headers)

        if not 200 <= response.status_code < 300:
            raise requests.HTTPError(
                f"Odds API returned HTTP "
                f"{response.status_code}"
            )

        try:
            return response.json()

        except requests.exceptions.JSONDecodeError:
            raise ValueError(
                "Odds API returned invalid JSON."
            ) from None

    def get_sports(self):

        return self._request("sports")

    def get_odds(self, sport_key):

        if not isinstance(sport_key, str) or not sport_key.strip():
            raise ValueError(
                "sport_key must be a non-empty string."
            )

        params = {
            "regions": OddsAPIConfig.DEFAULT_REGIONS,
            "markets": OddsAPIConfig.DEFAULT_MARKETS,
            "oddsFormat": OddsAPIConfig.DEFAULT_ODDS_FORMAT,
            "dateFormat": OddsAPIConfig.DEFAULT_DATE_FORMAT
        }

        return self._request(
            f"sports/{sport_key}/odds",
            params=params
        )
