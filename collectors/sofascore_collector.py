import requests

from collectors.base_collector import BaseCollector


class SofaScoreCollector(BaseCollector):

    BASE_URL = "https://api.sofascore.com/api/v1"

    def get_matches(self):
        print("Downloading matches from SofaScore")

        return []