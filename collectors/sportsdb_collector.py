
import time
import requests

from config.settings import HttpConfig, SportsDBConfig


class SportsDBCollector:

    def _request(self, endpoint, params=None):

        for attempt in range(HttpConfig.MAX_ATTEMPTS):

            response = requests.get(
                f"{SportsDBConfig.BASE_URL}/{endpoint}",
                params=params,
                headers={
                    "User-Agent": HttpConfig.USER_AGENT
                },
                timeout=HttpConfig.TIMEOUT
            )

            if response.status_code == 429:

                if attempt == HttpConfig.MAX_ATTEMPTS - 1:
                    response.raise_for_status()

                retry_after = response.headers.get("Retry-After")

                wait_time = (
                    int(retry_after)
                    if retry_after and retry_after.isdigit()
                    else HttpConfig.DEFAULT_RETRY_DELAY
                )

                print(
                    f"Rate limit reached. "
                    f"Waiting {wait_time} seconds..."
                )

                time.sleep(wait_time)

                continue

            response.raise_for_status()

            return response.json()

    def get_leagues(self):

        data = self._request("all_leagues.php")

        return data["leagues"]

    def get_matches(self, league_id):

        data = self._request(
            "eventsnextleague.php",
            params={"id": league_id}
        )

        return data.get("events") or []
