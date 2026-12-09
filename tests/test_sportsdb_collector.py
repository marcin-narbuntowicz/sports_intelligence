import unittest

from unittest.mock import Mock, patch

import requests

from config.settings import HttpConfig, SportsDBConfig
from collectors.sportsdb_collector import SportsDBCollector


class TestSportsDBCollector(unittest.TestCase):

    def setUp(self):

        self.collector = SportsDBCollector()

    @patch("collectors.sportsdb_collector.requests.get")
    def test_successful_initialization(self, mock_get):

        collector = SportsDBCollector()

        self.assertIsInstance(
            collector,
            SportsDBCollector
        )

        mock_get.assert_not_called()

    @patch("collectors.sportsdb_collector.requests.get")
    def test_successful_request(self, mock_get):

        expected_data = {
            "events": [
                {"idEvent": "2494140"}
            ]
        }

        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = expected_data

        mock_get.return_value = mock_response

        result = self.collector._request(
            "eventsnextleague.php",
            params={"id": "4328"}
        )

        self.assertEqual(result, expected_data)

        mock_get.assert_called_once_with(
            f"{SportsDBConfig.BASE_URL}/eventsnextleague.php",
            params={"id": "4328"},
            headers={
                "User-Agent": HttpConfig.USER_AGENT
            },
            timeout=HttpConfig.TIMEOUT
        )

        mock_response.raise_for_status.assert_called_once_with()

        mock_response.json.assert_called_once_with()

    @patch("collectors.sportsdb_collector.requests.get")
    def test_request_without_params(self, mock_get):

        expected_data = {
            "leagues": []
        }

        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = expected_data

        mock_get.return_value = mock_response

        result = self.collector._request(
            "all_leagues.php"
        )

        self.assertEqual(result, expected_data)

        mock_get.assert_called_once_with(
            f"{SportsDBConfig.BASE_URL}/all_leagues.php",
            params=None,
            headers={
                "User-Agent": HttpConfig.USER_AGENT
            },
            timeout=HttpConfig.TIMEOUT
        )

    @patch("collectors.sportsdb_collector.time.sleep")
    @patch("collectors.sportsdb_collector.requests.get")
    def test_no_retry_after_success(
        self, mock_get, mock_sleep
    ):

        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "events": []
        }

        mock_get.return_value = mock_response

        result = self.collector._request(
            "eventsnextleague.php",
            params={"id": "4328"}
        )

        self.assertEqual(
            result,
            {"events": []}
        )

        mock_get.assert_called_once()

        mock_sleep.assert_not_called()

    @patch.object(SportsDBCollector, "_request")
    def test_get_leagues(self, mock_request):

        expected_leagues = [
            {
                "idLeague": "4328",
                "strLeague": "English Premier League"
            },
            {
                "idLeague": "4331",
                "strLeague": "German Bundesliga"
            }
        ]

        mock_request.return_value = {
            "leagues": expected_leagues
        }

        result = self.collector.get_leagues()

        self.assertEqual(
            result,
            expected_leagues
        )

        mock_request.assert_called_once_with(
            "all_leagues.php"
        )

    @patch.object(SportsDBCollector, "_request")
    def test_get_leagues_empty_response(self, mock_request):

        mock_request.return_value = {
            "leagues": []
        }

        result = self.collector.get_leagues()

        self.assertEqual(result, [])

        mock_request.assert_called_once_with(
            "all_leagues.php"
        )

    @patch.object(SportsDBCollector, "_request")
    def test_get_matches(self, mock_request):

        expected_matches = [
            {
                "idEvent": "2494140",
                "idLeague": "4328",
                "strHomeTeam": "Fulham",
                "strAwayTeam": "Brentford"
            }
        ]

        mock_request.return_value = {
            "events": expected_matches
        }

        result = self.collector.get_matches("4328")

        self.assertEqual(
            result,
            expected_matches
        )

        mock_request.assert_called_once_with(
            "eventsnextleague.php",
            params={"id": "4328"}
        )

    @patch.object(SportsDBCollector, "_request")
    def test_get_matches_empty_responses(self, mock_request):

        test_cases = [
            ("empty_events", {"events": []}),
            ("null_events", {"events": None}),
            ("missing_events", {})
        ]

        for scenario, response_data in test_cases:

            with self.subTest(scenario=scenario):

                mock_request.reset_mock()

                mock_request.return_value = response_data

                result = self.collector.get_matches("4328")

                self.assertEqual(result, [])

                mock_request.assert_called_once_with(
                    "eventsnextleague.php",
                    params={"id": "4328"}
                )

    @patch.object(SportsDBCollector, "_request")
    def test_get_leagues_missing_field(self, mock_request):

        mock_request.return_value = {}

        with self.assertRaises(KeyError) as context:

            self.collector.get_leagues()

        self.assertEqual(
            context.exception.args,
            ("leagues",)
        )

        mock_request.assert_called_once_with(
            "all_leagues.php"
        )

if __name__ == "__main__":
    unittest.main()
