import requests


class SportsDBCollector:

    BASE_URL = "https://www.thesportsdb.com/api/v1/json/3"

    def get_leagues(self):

        response = requests.get(
            f"{self.BASE_URL}/all_leagues.php"
        )

        response.raise_for_status()

        data = response.json()

        return data["leagues"]