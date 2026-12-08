
import requests
from config.settings import BASE_URL


class SportsDBCollector:
    BASE_URL = BASE_URL

    def get_leagues(self):

        response = requests.get(
            f"{self.BASE_URL}/all_leagues.php",
            headers={
                "User-Agent": "Mozilla/5.0"
            },
            timeout=30
        )

        response.raise_for_status()

        data = response.json()

        return data["leagues"]
