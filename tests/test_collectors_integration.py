import unittest

from unittest.mock import Mock, patch, call

import requests
from requests.structures import CaseInsensitiveDict

from config.settings import (
    HttpConfig,
    SportsDBConfig,
    OddsAPIConfig
)

from collectors.sportsdb_collector import SportsDBCollector
from collectors.odds_collector import OddsCollector
from collectors.exceptions import CollectorNetworkError


class TestCollectorsIntegration(unittest.TestCase):

    def setUp(self):

        self.api_key_patcher = patch.object(
            OddsAPIConfig,
            "API_KEY",
            "TEST_API_KEY"
        )

        self.api_key_patcher.start()

        self.addCleanup(
            self.api_key_patcher.stop
        )

        self.sportsdb_collector = SportsDBCollector()

        self.odds_collector = OddsCollector()

    @patch("requests.get")
    def test_dual_collector_initialization(
        self, mock_get
    ):

        sportsdb_collector = SportsDBCollector()

        odds_collector = OddsCollector()

        self.assertIsInstance(
            sportsdb_collector,
            SportsDBCollector
        )

        self.assertIsInstance(
            odds_collector,
            OddsCollector
        )

        self.assertIsNot(
            sportsdb_collector,
            odds_collector
        )

        self.assertEqual(
            odds_collector.api_key,
            "TEST_API_KEY"
        )

        self.assertIsNone(
            odds_collector.requests_remaining
        )

        self.assertIsNone(
            odds_collector.requests_used
        )

        self.assertIsNone(
            odds_collector.last_request_cost
        )

        mock_get.assert_not_called()

    @patch("collectors.sportsdb_collector.time.sleep")
    @patch("requests.get")
    def test_successful_dual_collection(
        self, mock_get, mock_sleep
    ):

        expected_matches = [
            {
                "idEvent": "2494140",
                "idLeague": "4328",
                "strHomeTeam": "Fulham",
                "strAwayTeam": "Brentford"
            }
        ]

        expected_odds = [
            {
                "id": "test_odds_001",
                "sport_key": "soccer_epl",
                "home_team": "Fulham",
                "away_team": "Brentford",
                "bookmakers": []
            }
        ]

        # Arrange SportsDB response

        sportsdb_response = Mock()

        sportsdb_response.status_code = 200

        sportsdb_response.json.return_value = {
            "events": expected_matches
        }

        # Arrange Odds API response

        odds_response = Mock()

        odds_response.status_code = 200

        odds_response.headers = CaseInsensitiveDict({
            "x-requests-remaining": "496",
            "x-requests-used": "4",
            "x-requests-last": "1"
        })

        odds_response.json.return_value = expected_odds

        mock_get.side_effect = [
            sportsdb_response,
            odds_response
        ]

        # Act

        matches = self.sportsdb_collector.get_matches(
            "4328"
        )

        odds = self.odds_collector.get_odds(
            "soccer_epl"
        )

        # Assert datasets

        self.assertEqual(
            matches,
            expected_matches
        )

        self.assertEqual(
            odds,
            expected_odds
        )

        self.assertIsNot(
            matches,
            odds
        )

        # Assert HTTP requests

        self.assertEqual(
            mock_get.call_args_list,
            [
                call(
                    f"{SportsDBConfig.BASE_URL}/eventsnextleague.php",
                    params={
                        "id": "4328"
                    },
                    headers={
                        "User-Agent": HttpConfig.USER_AGENT
                    },
                    timeout=HttpConfig.TIMEOUT,
                    allow_redirects=False,
                ),
                call(
                    f"{OddsAPIConfig.BASE_URL}/sports/soccer_epl/odds",
                    params={
                        "regions": OddsAPIConfig.DEFAULT_REGIONS,
                        "markets": OddsAPIConfig.DEFAULT_MARKETS,
                        "oddsFormat": OddsAPIConfig.DEFAULT_ODDS_FORMAT,
                        "dateFormat": OddsAPIConfig.DEFAULT_DATE_FORMAT,
                        "apiKey": "TEST_API_KEY"
                    },
                    headers={
                        "User-Agent": HttpConfig.USER_AGENT
                    },
                    timeout=HttpConfig.TIMEOUT,
                    allow_redirects=False,
                )
            ]
        )

        # Assert quota monitoring

        self.assertEqual(
            self.odds_collector.requests_remaining,
            496
        )

        self.assertEqual(
            self.odds_collector.requests_used,
            4
        )

        self.assertEqual(
            self.odds_collector.last_request_cost,
            1
        )

        # Assert response processing

        sportsdb_response.json.assert_called_once()

        odds_response.json.assert_called_once()

        self.assertEqual(
            mock_get.call_count,
            2
        )

        mock_sleep.assert_not_called()

    @patch("collectors.sportsdb_collector.time.sleep")
    @patch("requests.get")
    def test_sportsdb_failure_isolation(
        self, mock_get, mock_sleep
    ):

        # Arrange

        expected_odds = [
            {
                "id": "test_odds_001",
                "sport_key": "soccer_epl",
                "home_team": "Fulham",
                "away_team": "Brentford",
                "bookmakers": []
            }
        ]

        odds_response = Mock()

        odds_response.status_code = 200

        odds_response.headers = CaseInsensitiveDict({
            "x-requests-remaining": "496",
            "x-requests-used": "4",
            "x-requests-last": "1"
        })

        odds_response.json.return_value = expected_odds

        mock_get.side_effect = [
            requests.ConnectionError(
                "Simulated SportsDB failure"
            )
            for _ in range(HttpConfig.MAX_ATTEMPTS)
        ] + [odds_response]

        # Act & Assert SportsDB failure

        with self.assertRaises(
            CollectorNetworkError
        ):

            self.sportsdb_collector.get_matches(
                "4328"
            )

        self.assertIsNone(
            self.odds_collector.requests_remaining
        )

        self.assertIsNone(
            self.odds_collector.requests_used
        )

        self.assertIsNone(
            self.odds_collector.last_request_cost
        )

        # Act Odds API collection

        odds = self.odds_collector.get_odds(
            "soccer_epl"
        )

        # Assert

        self.assertEqual(
            odds,
            expected_odds
        )

        self.assertEqual(
            self.odds_collector.requests_remaining,
            496
        )

        self.assertEqual(
            mock_get.call_count,
            4
        )

        self.assertEqual(
            [
                request_call.args[0]
                for request_call in mock_get.call_args_list
            ],
            [
                f"{SportsDBConfig.BASE_URL}/eventsnextleague.php",
                f"{SportsDBConfig.BASE_URL}/eventsnextleague.php",
                f"{SportsDBConfig.BASE_URL}/eventsnextleague.php",
                f"{OddsAPIConfig.BASE_URL}/sports/soccer_epl/odds",
            ],
        )

        odds_response.json.assert_called_once()

        self.assertEqual(
            mock_sleep.call_args_list,
            [call(2.0), call(4.0)],
        )

    @patch("collectors.sportsdb_collector.time.sleep")
    @patch("requests.get")
    def test_odds_api_failure_isolation(
        self, mock_get, mock_sleep
    ):

        # Arrange

        expected_matches = [
            {
                "idEvent": "2494140",
                "idLeague": "4328",
                "strHomeTeam": "Fulham",
                "strAwayTeam": "Brentford"
            }
        ]

        sportsdb_response = Mock()

        sportsdb_response.status_code = 200

        sportsdb_response.json.return_value = {
            "events": expected_matches
        }

        self.odds_collector.requests_remaining = 496
        self.odds_collector.requests_used = 4
        self.odds_collector.last_request_cost = 1

        mock_get.side_effect = [
            requests.ConnectionError(
                "Simulated Odds API failure"
            ),
            sportsdb_response
        ]

        # Act & Assert Odds API failure

        with self.assertRaises(
            CollectorNetworkError
        ) as context:

            self.odds_collector.get_odds(
                "soccer_epl"
            )

        error = context.exception

        self.assertEqual(
            error.provider,
            "Odds API",
        )

        self.assertEqual(
            error.endpoint,
            "sports/odds",
        )

        self.assertEqual(
            error.message,
            "Request communication failed",
        )

        self.assertEqual(error.attempt, 1)
        self.assertIsNone(error.status_code)

        self.assertNotIn(
            self.odds_collector.api_key,
            str(error),
        )

        # Act SportsDB collection

        matches = self.sportsdb_collector.get_matches(
            "4328"
        )

        # Assert

        self.assertEqual(
            matches,
            expected_matches
        )

        self.assertEqual(
            self.odds_collector.requests_remaining,
            496
        )

        self.assertEqual(
            self.odds_collector.requests_used,
            4
        )

        self.assertEqual(
            self.odds_collector.last_request_cost,
            1
        )

        self.assertEqual(
            mock_get.call_count,
            2
        )

        self.assertEqual(
            mock_get.call_args_list[0].args[0],
            f"{OddsAPIConfig.BASE_URL}/sports/soccer_epl/odds"
        )

        self.assertEqual(
            mock_get.call_args_list[1].args[0],
            f"{SportsDBConfig.BASE_URL}/eventsnextleague.php"
        )

        sportsdb_response.json.assert_called_once()

        mock_sleep.assert_not_called()

    @patch("collectors.sportsdb_collector.time.sleep")
    @patch("requests.get")
    def test_sportsdb_recovery(
        self, mock_get, mock_sleep
    ):

        # Arrange

        initial_matches = [
            {"idEvent": "2494140"}
        ]

        recovered_matches = [
            {"idEvent": "2494141"}
        ]

        initial_response = Mock()

        initial_response.status_code = 200

        initial_response.json.return_value = {
            "events": initial_matches
        }

        recovered_response = Mock()

        recovered_response.status_code = 200

        recovered_response.json.return_value = {
            "events": recovered_matches
        }

        mock_get.side_effect = (
            [initial_response]
            + [
                requests.ConnectionError(
                    "Simulated SportsDB failure"
                )
                for _ in range(HttpConfig.MAX_ATTEMPTS)
            ]
            + [recovered_response]
        )

        # Act & Assert initial collection

        first_result = self.sportsdb_collector.get_matches(
            "4328"
        )

        self.assertEqual(
            first_result,
            initial_matches
        )

        # Act & Assert failure

        with self.assertRaises(
            CollectorNetworkError
        ):

            self.sportsdb_collector.get_matches(
                "4328"
            )

        # Act & Assert recovery

        recovered_result = (
            self.sportsdb_collector.get_matches(
                "4328"
            )
        )

        self.assertEqual(
            recovered_result,
            recovered_matches
        )

        self.assertNotEqual(
            first_result,
            recovered_result
        )

        self.assertEqual(
            mock_get.call_count,
            5,
        )

        initial_response.json.assert_called_once()

        recovered_response.json.assert_called_once()

        self.assertEqual(
            mock_sleep.call_args_list,
            [call(2.0), call(4.0)],
        )

    @patch("requests.get")
    def test_odds_api_recovery(
        self, mock_get
    ):

        # Arrange

        initial_odds = [
            {
                "id": "test_odds_001",
                "sport_key": "soccer_epl",
                "bookmakers": []
            }
        ]

        recovered_odds = [
            {
                "id": "test_odds_002",
                "sport_key": "soccer_epl",
                "bookmakers": []
            }
        ]

        initial_response = Mock()

        initial_response.status_code = 200

        initial_response.headers = CaseInsensitiveDict({
            "x-requests-remaining": "496",
            "x-requests-used": "4",
            "x-requests-last": "1"
        })

        initial_response.json.return_value = initial_odds

        recovered_response = Mock()

        recovered_response.status_code = 200

        recovered_response.headers = CaseInsensitiveDict({
            "x-requests-remaining": "495",
            "x-requests-used": "5",
            "x-requests-last": "1"
        })

        recovered_response.json.return_value = recovered_odds

        mock_get.side_effect = [
            initial_response,
            requests.ConnectionError(
                "Simulated Odds API failure"
            ),
            recovered_response
        ]

        # Act & Assert initial collection

        first_result = self.odds_collector.get_odds(
            "soccer_epl"
        )

        self.assertEqual(
            first_result,
            initial_odds
        )

        self.assertEqual(
            self.odds_collector.requests_remaining,
            496
        )

        self.assertEqual(
            self.odds_collector.requests_used,
            4
        )

        self.assertEqual(
            self.odds_collector.last_request_cost,
            1
        )

        # Act & Assert failure

        with self.assertRaises(
            CollectorNetworkError
        ):

            self.odds_collector.get_odds(
                "soccer_epl"
            )

        # Assert quota preservation

        self.assertEqual(
            self.odds_collector.requests_remaining,
            496
        )

        self.assertEqual(
            self.odds_collector.requests_used,
            4
        )

        self.assertEqual(
            self.odds_collector.last_request_cost,
            1
        )

        # Act & Assert recovery

        recovered_result = self.odds_collector.get_odds(
            "soccer_epl"
        )

        self.assertEqual(
            recovered_result,
            recovered_odds
        )

        self.assertNotEqual(
            first_result,
            recovered_result
        )

        # Assert updated quota

        self.assertEqual(
            self.odds_collector.requests_remaining,
            495
        )

        self.assertEqual(
            self.odds_collector.requests_used,
            5
        )

        self.assertEqual(
            self.odds_collector.last_request_cost,
            1
        )

        self.assertEqual(
            mock_get.call_count,
            3
        )

        initial_response.json.assert_called_once()

        recovered_response.json.assert_called_once()

if __name__ == "__main__":
    unittest.main()
