import traceback
import unittest

import requests
from collectors.exceptions import (
    CollectorConfigurationError,
    CollectorNetworkError,
    CollectorTimeoutError,
    CollectorHTTPError,
    CollectorResponseError,
    RateLimitError,
)
from unittest.mock import Mock, patch

from requests.structures import CaseInsensitiveDict

from config.settings import HttpConfig, OddsAPIConfig
from collectors.odds_collector import OddsCollector


class TestOddsCollector(unittest.TestCase):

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

        self.collector = OddsCollector()

    def test_successful_initialization(self):

        self.assertEqual(
            self.collector.api_key,
            "TEST_API_KEY"
        )

        self.assertIsNone(
            self.collector.requests_remaining
        )

        self.assertIsNone(
            self.collector.requests_used
        )

        self.assertIsNone(
            self.collector.last_request_cost
        )

    @patch("collectors.odds_collector.requests.get")
    def test_successful_request(self, mock_get):

        expected_data = [
            {"id": "test_event_001"}
        ]

        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.headers = {}
        mock_response.json.return_value = expected_data

        mock_get.return_value = mock_response

        result = self.collector._request(
            "sports/soccer_epl/odds",
            params={"regions": "eu"}
        )

        self.assertEqual(result, expected_data)

        mock_get.assert_called_once_with(
            f"{OddsAPIConfig.BASE_URL}/sports/soccer_epl/odds",
            params={
                "regions": "eu",
                "apiKey": "TEST_API_KEY"
            },
            headers={
                "User-Agent": HttpConfig.USER_AGENT
            },
            timeout=HttpConfig.TIMEOUT,
            allow_redirects=False,
        )

        mock_response.json.assert_called_once_with()

    @patch("collectors.odds_collector.requests.get")
    def test_original_params_not_modified(self, mock_get):

        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.headers = {}
        mock_response.json.return_value = []

        mock_get.return_value = mock_response

        original_params = {
            "regions": "eu",
            "markets": "h2h"
        }

        expected_params = original_params.copy()

        self.collector._request(
            "sports/soccer_epl/odds",
            params=original_params
        )

        self.assertEqual(
            original_params,
            expected_params
        )

        self.assertNotIn(
            "apiKey",
            original_params
        )

    @patch("collectors.odds_collector.requests.get")
    def test_request_without_params(self, mock_get):

        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.headers = {}
        mock_response.json.return_value = []

        mock_get.return_value = mock_response

        result = self.collector._request("sports")

        self.assertEqual(result, [])

        mock_get.assert_called_once_with(
            f"{OddsAPIConfig.BASE_URL}/sports",
            params={
                "apiKey": "TEST_API_KEY"
            },
            headers={
                "User-Agent": HttpConfig.USER_AGENT
            },
            timeout=HttpConfig.TIMEOUT,
            allow_redirects=False,
        )

    @patch("collectors.odds_collector.requests.get")
    def test_api_key_override_protection(self, mock_get):

        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.headers = {}
        mock_response.json.return_value = []

        mock_get.return_value = mock_response

        params = {
            "apiKey": "INVALID_EXTERNAL_KEY",
            "regions": "eu"
        }

        self.collector._request(
            "sports/soccer_epl/odds",
            params=params
        )

        sent_params = mock_get.call_args.kwargs["params"]

        self.assertEqual(
            sent_params["apiKey"],
            "TEST_API_KEY"
        )

        self.assertEqual(
            params["apiKey"],
            "INVALID_EXTERNAL_KEY"
        )


    def test_missing_api_key(self):
        with patch.object(OddsAPIConfig, "API_KEY", None):
            with self.assertRaises(
                CollectorConfigurationError
            ) as context:
                OddsCollector()

        error = context.exception

        self.assertEqual(error.provider, "Odds API")
        self.assertEqual(error.endpoint, "configuration")
        self.assertIsNone(error.status_code)
        self.assertIsNone(error.attempt)

        self.assertEqual(
            error.message,
            "ODDS_API_KEY is missing or invalid. "
            "Please configure it in the .env file.",
        )

    def test_empty_api_key(self):
        with patch.object(OddsAPIConfig, "API_KEY", ""):
            with self.assertRaises(
                CollectorConfigurationError
            ):
                OddsCollector()

    def test_whitespace_api_key(self):
        with patch.object(OddsAPIConfig, "API_KEY", "   "):
            with self.assertRaises(
                CollectorConfigurationError
            ):
                OddsCollector()


    @patch("requests.get")
    def test_initialization_without_http_requests(self, mock_get):

        OddsCollector()

        mock_get.assert_not_called()

    def test_independent_collector_instances(self):

        second_collector = OddsCollector()

        self.collector.requests_remaining = 496
        self.collector.requests_used = 4
        self.collector.last_request_cost = 1

        self.assertIsNot(
            self.collector,
            second_collector
        )

        self.assertIsNone(
            second_collector.requests_remaining
        )

        self.assertIsNone(
            second_collector.requests_used
        )

        self.assertIsNone(
            second_collector.last_request_cost
        )


    @patch("collectors.odds_collector.requests.get")
    def test_http_errors(self, mock_get):
        test_cases = [
            (401, CollectorHTTPError),
            (403, CollectorHTTPError),
            (429, RateLimitError),
            (500, CollectorHTTPError),
        ]

        for status_code, expected_type in test_cases:
            with self.subTest(status_code=status_code):
                mock_get.reset_mock()

                mock_response = Mock()
                mock_response.status_code = status_code
                mock_response.headers = {}

                mock_get.return_value = mock_response

                with self.assertRaises(
                    expected_type
                ) as context:
                    self.collector._request(
                        "sports/soccer_epl/odds"
                    )

                error = context.exception

                self.assertIs(type(error), expected_type)
                self.assertEqual(error.provider, "Odds API")
                self.assertEqual(error.endpoint, "sports/odds")
                self.assertEqual(error.status_code, status_code)
                self.assertEqual(error.attempt, 1)

                self.assertIsNone(error.retry_after)

                self.assertNotIn(
                    self.collector.api_key,
                    str(error),
                )

                mock_get.assert_called_once()

                if 400 <= status_code < 500:
                    mock_response.json.assert_called_once()
                else:
                    mock_response.json.assert_not_called()


    @patch("collectors.odds_collector.requests.get")
    def test_network_exceptions(self, mock_get):
        test_cases = [
            (
                requests.ConnectionError,
                CollectorNetworkError,
                "Request communication failed",
            ),
            (
                requests.Timeout,
                CollectorTimeoutError,
                "Request timed out",
            ),
            (
                requests.ConnectTimeout,
                CollectorTimeoutError,
                "Request timed out",
            ),
            (
                requests.ReadTimeout,
                CollectorTimeoutError,
                "Request timed out",
            ),
        ]

        for source_type, target_type, message in test_cases:
            with self.subTest(
                exception_type=source_type.__name__
            ):
                mock_get.reset_mock()

                original_error = source_type(
                    f"Simulated failure: "
                    f"{self.collector.api_key}"
                )

                mock_get.side_effect = original_error

                with self.assertRaises(
                    target_type
                ) as context:
                    try:
                        self.collector._request(
                            "sports/soccer_epl/odds"
                        )

                    except target_type:
                        formatted_traceback = (
                            traceback.format_exc()
                        )

                        self.assertNotIn(
                            self.collector.api_key,
                            formatted_traceback,
                        )

                        raise

                error = context.exception

                self.assertIs(type(error), target_type)
                self.assertIsNot(error, original_error)
                self.assertEqual(error.provider, "Odds API")
                self.assertEqual(error.endpoint, "sports/odds")
                self.assertEqual(error.message, message)
                self.assertEqual(error.attempt, 1)

                self.assertIsNone(error.status_code)
                self.assertIsNone(error.retry_after)
                self.assertIsNone(error.__context__)
                self.assertIsNone(error.__cause__)

                for representation in (
                    str(error),
                    repr(error),
                    repr(vars(error)),
                ):
                    self.assertNotIn(
                        self.collector.api_key,
                        representation,
                    )

                mock_get.assert_called_once()


    @patch("collectors.odds_collector.requests.get")
    def test_invalid_json_responses(self, mock_get):
        invalid_bodies = {
            "html": b"<html>Server error</html>",
            "empty": b"",
            "incomplete": b'{"events": [',
            "sensitive": (
                f"Invalid response: "
                f"{self.collector.api_key}"
            ).encode("utf-8"),
        }

        for scenario, body in invalid_bodies.items():
            with self.subTest(scenario=scenario):
                mock_get.reset_mock()

                response = requests.Response()
                response.status_code = 200
                response._content = body
                response.encoding = "utf-8"

                mock_get.return_value = response

                with self.assertRaises(
                    CollectorResponseError
                ) as context:
                    try:
                        self.collector._request("sports")

                    except CollectorResponseError:
                        formatted_traceback = (
                            traceback.format_exc()
                        )

                        self.assertNotIn(
                            self.collector.api_key,
                            formatted_traceback,
                        )

                        raise

                error = context.exception

                self.assertEqual(error.provider, "Odds API")
                self.assertEqual(error.endpoint, "sports")
                self.assertEqual(error.status_code, 200)
                self.assertEqual(error.attempt, 1)
                self.assertEqual(
                    error.message,
                    "Invalid JSON response",
                )

                self.assertIsNone(error.__context__)
                self.assertIsNone(error.__cause__)

                for representation in (
                    str(error),
                    repr(error),
                    repr(vars(error)),
                ):
                    self.assertNotIn(
                        self.collector.api_key,
                        representation,
                    )

                mock_get.assert_called_once()


    @patch.object(OddsCollector, "_request")
    def test_get_sports(self, mock_request):

        expected_sports = [
            {
                "key": "soccer_epl",
                "title": "EPL",
                "active": True
            }
        ]

        mock_request.return_value = expected_sports

        result = self.collector.get_sports()

        self.assertEqual(result, expected_sports)

        mock_request.assert_called_once_with("sports")

    @patch.object(OddsCollector, "_request")
    def test_get_sports_empty_response(self, mock_request):

        mock_request.return_value = []

        result = self.collector.get_sports()

        self.assertEqual(result, [])

        mock_request.assert_called_once_with("sports")

    @patch.object(OddsCollector, "_request")
    def test_get_odds(self, mock_request):

        expected_events = [
            {
                "id": "test_event_001",
                "sport_key": "soccer_epl",
                "home_team": "Fulham",
                "away_team": "Brentford",
                "bookmakers": []
            }
        ]

        mock_request.return_value = expected_events

        result = self.collector.get_odds("soccer_epl")

        self.assertEqual(result, expected_events)

        mock_request.assert_called_once_with(
            "sports/soccer_epl/odds",
            params={
                "regions": OddsAPIConfig.DEFAULT_REGIONS,
                "markets": OddsAPIConfig.DEFAULT_MARKETS,
                "oddsFormat": OddsAPIConfig.DEFAULT_ODDS_FORMAT,
                "dateFormat": OddsAPIConfig.DEFAULT_DATE_FORMAT
            }
        )

    @patch.object(OddsCollector, "_request")
    def test_get_odds_empty_response(self, mock_request):

        mock_request.return_value = []

        result = self.collector.get_odds("soccer_epl")

        self.assertEqual(result, [])

        mock_request.assert_called_once()

    @patch.object(OddsCollector, "_request")
    def test_get_odds_supported_leagues(self, mock_request):

        sport_keys = [
            "soccer_epl",
            "soccer_efl_champ",
            "soccer_spl",
            "soccer_germany_bundesliga",
            "soccer_italy_serie_a",
            "soccer_france_ligue_one",
            "soccer_spain_la_liga",
            "soccer_greece_super_league",
            "soccer_netherlands_eredivisie",
            "soccer_belgium_first_div"
        ]

        expected_params = {
            "regions": OddsAPIConfig.DEFAULT_REGIONS,
            "markets": OddsAPIConfig.DEFAULT_MARKETS,
            "oddsFormat": OddsAPIConfig.DEFAULT_ODDS_FORMAT,
            "dateFormat": OddsAPIConfig.DEFAULT_DATE_FORMAT
        }

        for sport_key in sport_keys:

            with self.subTest(sport_key=sport_key):

                mock_request.reset_mock()

                expected_events = [
                    {"sport_key": sport_key}
                ]

                mock_request.return_value = expected_events

                result = self.collector.get_odds(sport_key)

                self.assertEqual(result, expected_events)

                mock_request.assert_called_once_with(
                    f"sports/{sport_key}/odds",
                    params=expected_params
                )


    @patch.object(OddsCollector, "_request")
    def test_invalid_sport_keys(self, mock_request):
        invalid_sport_keys = [
            "",
            "   ",
            None,
            123,
            1.5,
            True,
            [],
            {},
        ]

        for sport_key in invalid_sport_keys:
            with self.subTest(
                sport_key=sport_key,
                input_type=type(sport_key).__name__,
            ):
                mock_request.reset_mock()

                with self.assertRaises(
                    CollectorConfigurationError
                ) as context:
                    self.collector.get_odds(sport_key)

                error = context.exception

                self.assertEqual(error.provider, "Odds API")
                self.assertEqual(error.endpoint, "sports/odds")
                self.assertEqual(
                    error.message,
                    "sport_key must contain only lowercase ASCII "
                    "letters, digits, or underscores."
                )

                self.assertIsNone(error.status_code)
                self.assertIsNone(error.attempt)

                mock_request.assert_not_called()


    def _assert_quota(self, remaining, used, last_cost):

        self.assertEqual(
            self.collector.requests_remaining,
            remaining
        )

        self.assertEqual(
            self.collector.requests_used,
            used
        )

        self.assertEqual(
            self.collector.last_request_cost,
            last_cost
        )

    def test_valid_quota_headers(self):

        headers = {
            "x-requests-remaining": "498",
            "x-requests-used": "2",
            "x-requests-last": "1"
        }

        self.collector._update_quota(headers)

        self._assert_quota(498, 2, 1)

        self.assertIsInstance(
            self.collector.requests_remaining,
            int
        )

        self.assertIsInstance(
            self.collector.requests_used,
            int
        )

        self.assertIsInstance(
            self.collector.last_request_cost,
            int
        )

    def test_quota_edge_cases(self):

        test_cases = [
            ("missing", {}, (498, 2, 1)),

            (
                "partial",
                {"x-requests-remaining": "490"},
                (490, 2, 1)
            ),

            (
                "invalid_string",
                {"x-requests-remaining": "abc"},
                (498, 2, 1)
            ),

            (
                "empty_string",
                {"x-requests-remaining": ""},
                (498, 2, 1)
            ),

            (
                "none",
                {"x-requests-remaining": None},
                (498, 2, 1)
            ),

            (
                "invalid_type",
                {"x-requests-remaining": []},
                (498, 2, 1)
            ),

            (
                "negative",
                {"x-requests-remaining": "-10"},
                (498, 2, 1)
            ),

            (
                "zero",
                {
                    "x-requests-remaining": "0",
                    "x-requests-used": "500",
                    "x-requests-last": "0"
                },
                (0, 500, 0)
            ),

            (
                "mixed",
                {
                    "x-requests-remaining": "489",
                    "x-requests-used": "invalid",
                    "x-requests-last": "-1"
                },
                (489, 2, 1)
            )
        ]

        for scenario, headers, expected in test_cases:

            with self.subTest(scenario=scenario):

                self.collector.requests_remaining = 498
                self.collector.requests_used = 2
                self.collector.last_request_cost = 1

                self.collector._update_quota(headers)

                self._assert_quota(*expected)

    def test_missing_initial_quota_headers(self):

        self.collector._update_quota({})

        self._assert_quota(None, None, None)

    def test_repeated_quota_updates(self):

        self.collector._update_quota({
            "x-requests-remaining": "498",
            "x-requests-used": "2",
            "x-requests-last": "1"
        })

        self._assert_quota(498, 2, 1)

        self.collector._update_quota({
            "x-requests-remaining": "497",
            "x-requests-used": "3",
            "x-requests-last": "1"
        })

        self._assert_quota(497, 3, 1)

    @patch("collectors.odds_collector.requests.get")
    def test_automatic_quota_update(self, mock_get):

        mock_response = Mock()
        mock_response.status_code = 200

        mock_response.headers = CaseInsensitiveDict({
            "X-Requests-Remaining": "497",
            "X-Requests-Used": "3",
            "X-Requests-Last": "1"
        })

        mock_response.json.return_value = []

        mock_get.return_value = mock_response

        self._assert_quota(None, None, None)

        result = self.collector._request("sports")

        self.assertEqual(result, [])

        self._assert_quota(497, 3, 1)

        mock_get.assert_called_once()

    @patch("collectors.odds_collector.requests.get")
    def test_quota_update_after_http_error(self, mock_get):

        mock_response = Mock()
        mock_response.status_code = 429

        mock_response.headers = {
            "x-requests-remaining": "0",
            "x-requests-used": "500",
            "x-requests-last": "0"
        }

        mock_get.return_value = mock_response

        with self.assertRaises(RateLimitError):

            self.collector._request("sports")

        self._assert_quota(0, 500, 0)

        mock_get.assert_called_once()

        mock_response.json.assert_called_once()

    @patch("collectors.odds_collector.requests.get")
    def test_quota_preserved_after_network_failure(
        self, mock_get
    ):

        self.collector.requests_remaining = 498
        self.collector.requests_used = 2
        self.collector.last_request_cost = 1

        exception_types = [
            requests.ConnectionError,
            requests.Timeout
        ]

        for exception_type in exception_types:

            with self.subTest(
                exception_type=exception_type.__name__
            ):

                mock_get.reset_mock()

                mock_get.side_effect = exception_type(
                    "Simulated network failure"
                )

                with self.assertRaises(
                    (CollectorNetworkError, CollectorTimeoutError)
                ):

                    self.collector._request(
                        "sports/soccer_epl/odds"
                    )

                self._assert_quota(498, 2, 1)

                mock_get.assert_called_once()

    @patch("collectors.odds_collector.requests.get")
    def test_quota_update_after_invalid_json(self, mock_get):

        response = requests.Response()
        response.status_code = 200
        response.encoding = "utf-8"
        response._content = b"Invalid JSON"

        response.headers = CaseInsensitiveDict({
            "x-requests-remaining": "497",
            "x-requests-used": "3",
            "x-requests-last": "1"
        })

        mock_get.return_value = response

        with self.assertRaises(CollectorResponseError):

            self.collector._request("sports")

        self._assert_quota(497, 3, 1)

        mock_get.assert_called_once()

    @patch("collectors.odds_collector.requests.get")
    def test_quota_preserved_without_headers(self, mock_get):

        self.collector.requests_remaining = 498
        self.collector.requests_used = 2
        self.collector.last_request_cost = 1

        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.headers = {}
        mock_response.json.return_value = []

        mock_get.return_value = mock_response

        result = self.collector._request("sports")

        self.assertEqual(result, [])

        self._assert_quota(498, 2, 1)

        mock_get.assert_called_once()


    def test_invalid_api_key_types(self):
        invalid_keys = [
            123,
            1.5,
            True,
            [],
            {},
            b"TEST_API_KEY",
        ]

        for api_key in invalid_keys:
            with self.subTest(
                input_type=type(api_key).__name__
            ):
                with patch.object(
                    OddsAPIConfig,
                    "API_KEY",
                    api_key,
                ):
                    with self.assertRaises(
                        CollectorConfigurationError
                    ) as context:
                        OddsCollector()

                error = context.exception

                self.assertEqual(error.provider, "Odds API")
                self.assertEqual(
                    error.endpoint,
                    "configuration",
                )

                self.assertIsNone(error.status_code)
                self.assertIsNone(error.attempt)

    @patch("collectors.odds_collector.requests.get")
    def test_sensitive_http_response(self, mock_get):
        secret = self.collector.api_key

        response = requests.Response()
        response.status_code = 401
        response.url = (
            f"https://example.com/sports?apiKey={secret}"
        )
        response._content = secret.encode("utf-8")

        mock_get.return_value = response

        with self.assertRaises(
            CollectorHTTPError
        ) as context:
            try:
                self.collector._request("sports")

            except CollectorHTTPError:
                self.assertNotIn(
                    secret,
                    traceback.format_exc(),
                )
                raise

        error = context.exception

        self.assertEqual(error.status_code, 401)

        for representation in (
            str(error),
            repr(error),
            repr(vars(error)),
        ):
            self.assertNotIn(secret, representation)

        self.assertFalse(hasattr(error, "response"))
        self.assertFalse(hasattr(error, "request"))
        self.assertIsNone(error.__context__)
        self.assertIsNone(error.__cause__)

        mock_get.assert_called_once()

    @patch("collectors.odds_collector.requests.get")
    def test_unexpected_redirect_status(self, mock_get):
        response = Mock()
        response.status_code = 302
        response.headers = {}

        mock_get.return_value = response

        with self.assertRaises(
            CollectorHTTPError
        ) as context:
            self.collector._request("sports")

        self.assertEqual(
            context.exception.status_code,
            302,
        )

        self.assertEqual(context.exception.attempt, 1)

        mock_get.assert_called_once()
        response.json.assert_not_called()

    @patch("collectors.odds_collector.requests.get")
    def test_rate_limit_without_automatic_retry(
        self, mock_get
    ):
        response = Mock()
        response.status_code = 429
        response.headers = {
            "Retry-After": "60",
            "x-requests-remaining": "497",
            "x-requests-used": "3",
            "x-requests-last": "0",
        }

        mock_get.return_value = response

        with self.assertRaises(RateLimitError) as context:
            self.collector.get_odds("soccer_epl")

        error = context.exception

        self.assertEqual(error.status_code, 429)
        self.assertEqual(error.attempt, 1)
        self.assertEqual(error.retry_after, 60.0)
        self.assertEqual(
            error.endpoint,
            "sports/odds",
        )

        self._assert_quota(497, 3, 0)

        mock_get.assert_called_once()
        response.json.assert_called_once()

    @patch("collectors.odds_collector.requests.get")
    def test_configuration_failure_without_http_request(
        self, mock_get
    ):
        with patch.object(
            OddsAPIConfig,
            "API_KEY",
            None,
        ):
            with self.assertRaises(
                CollectorConfigurationError
            ):
                OddsCollector()

        mock_get.assert_not_called()


if __name__ == "__main__":
    unittest.main()
