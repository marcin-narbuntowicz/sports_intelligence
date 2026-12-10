import unittest

from unittest.mock import Mock, patch, call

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

    def _create_response(
        self, status_code, headers=None, data=None
    ):

        response = Mock()

        response.status_code = status_code
        response.headers = headers or {}
        response.json.return_value = data

        if 400 <= status_code < 600:

            response.raise_for_status.side_effect = (
                requests.HTTPError(
                    f"HTTP {status_code}"
                )
            )

        return response

    @patch("collectors.sportsdb_collector.time.sleep")
    @patch("collectors.sportsdb_collector.requests.get")
    def test_retry_after_rate_limit(
        self, mock_get, mock_sleep
    ):

        expected_data = {
            "events": [
                {"idEvent": "2494140"}
            ]
        }

        rate_limit_response = self._create_response(
            status_code=429,
            headers={"Retry-After": "120"}
        )

        success_response = self._create_response(
            status_code=200,
            data=expected_data
        )

        mock_get.side_effect = [
            rate_limit_response,
            success_response
        ]

        result = self.collector._request(
            "eventsnextleague.php",
            params={"id": "4328"}
        )

        self.assertEqual(result, expected_data)

        expected_call = call(
            f"{SportsDBConfig.BASE_URL}/eventsnextleague.php",
            params={"id": "4328"},
            headers={
                "User-Agent": HttpConfig.USER_AGENT
            },
            timeout=HttpConfig.TIMEOUT
        )

        self.assertEqual(
            mock_get.call_args_list,
            [expected_call, expected_call]
        )

        mock_sleep.assert_called_once_with(120)

        rate_limit_response.json.assert_not_called()

        rate_limit_response.raise_for_status.assert_not_called()

        success_response.raise_for_status.assert_called_once()

        success_response.json.assert_called_once()

    @patch("collectors.sportsdb_collector.time.sleep")
    @patch("collectors.sportsdb_collector.requests.get")
    def test_retry_after_edge_cases(
        self, mock_get, mock_sleep
    ):

        test_cases = [
            (
                "missing",
                {},
                HttpConfig.DEFAULT_RETRY_DELAY
            ),
            (
                "invalid",
                {"Retry-After": "invalid"},
                HttpConfig.DEFAULT_RETRY_DELAY
            ),
            (
                "empty",
                {"Retry-After": ""},
                HttpConfig.DEFAULT_RETRY_DELAY
            ),
            (
                "negative",
                {"Retry-After": "-10"},
                HttpConfig.DEFAULT_RETRY_DELAY
            ),
            (
                "zero",
                {"Retry-After": "0"},
                0
            )
        ]

        for scenario, headers, expected_delay in test_cases:

            with self.subTest(scenario=scenario):

                mock_get.reset_mock()
                mock_sleep.reset_mock()

                rate_limit_response = self._create_response(
                    status_code=429,
                    headers=headers
                )

                success_response = self._create_response(
                    status_code=200,
                    data={"events": []}
                )

                mock_get.side_effect = [
                    rate_limit_response,
                    success_response
                ]

                result = self.collector._request(
                    "eventsnextleague.php",
                    params={"id": "4328"}
                )

                self.assertEqual(
                    result,
                    {"events": []}
                )

                self.assertEqual(
                    mock_get.call_count,
                    2
                )

                mock_sleep.assert_called_once_with(
                    expected_delay
                )

                rate_limit_response.json.assert_not_called()

    @patch("collectors.sportsdb_collector.time.sleep")
    @patch("collectors.sportsdb_collector.requests.get")
    def test_multiple_retries(
        self, mock_get, mock_sleep
    ):

        first_response = self._create_response(
            status_code=429,
            headers={"Retry-After": "30"}
        )

        second_response = self._create_response(
            status_code=429,
            headers={"Retry-After": "60"}
        )

        success_response = self._create_response(
            status_code=200,
            data={"events": []}
        )

        mock_get.side_effect = [
            first_response,
            second_response,
            success_response
        ]

        result = self.collector._request(
            "eventsnextleague.php",
            params={"id": "4328"}
        )

        self.assertEqual(
            result,
            {"events": []}
        )

        self.assertEqual(
            mock_get.call_count,
            3
        )

        self.assertEqual(
            mock_sleep.call_args_list,
            [
                call(30),
                call(60)
            ]
        )

        first_response.json.assert_not_called()

        second_response.json.assert_not_called()

        success_response.json.assert_called_once()

    @patch("collectors.sportsdb_collector.time.sleep")
    @patch("collectors.sportsdb_collector.requests.get")
    def test_maximum_retry_attempts(
        self, mock_get, mock_sleep
    ):

        responses = [
            self._create_response(
                status_code=429,
                headers={"Retry-After": "60"}
            )
            for _ in range(HttpConfig.MAX_ATTEMPTS)
        ]

        mock_get.side_effect = responses

        with self.assertRaises(
            requests.HTTPError
        ) as context:

            self.collector._request(
                "eventsnextleague.php",
                params={"id": "4328"}
            )

        self.assertEqual(
            str(context.exception),
            "HTTP 429"
        )

        self.assertEqual(
            mock_get.call_count,
            HttpConfig.MAX_ATTEMPTS
        )

        self.assertEqual(
            mock_sleep.call_count,
            HttpConfig.MAX_ATTEMPTS - 1
        )

        self.assertEqual(
            mock_sleep.call_args_list,
            [call(60)] * (HttpConfig.MAX_ATTEMPTS - 1)
        )

        for response in responses:

            response.json.assert_not_called()

        for response in responses[:-1]:

            response.raise_for_status.assert_not_called()

        responses[-1].raise_for_status.assert_called_once()

    @patch("collectors.sportsdb_collector.time.sleep")
    @patch("collectors.sportsdb_collector.requests.get")
    def test_http_error_propagation(
        self, mock_get, mock_sleep
    ):

        status_codes = [
            400,
            401,
            403,
            404,
            500,
            503
        ]

        for status_code in status_codes:

            with self.subTest(status_code=status_code):

                mock_get.reset_mock()
                mock_sleep.reset_mock()

                response = requests.Response()
                response.status_code = status_code
                response.url = (
                    "https://example.com/test"
                )

                mock_get.return_value = response

                with patch.object(
                    response, "json"
                ) as mock_json:

                    with self.assertRaises(
                        requests.HTTPError
                    ) as context:

                        self.collector._request(
                            "all_leagues.php"
                        )

                    self.assertEqual(
                        context.exception.response.status_code,
                        status_code
                    )

                    mock_json.assert_not_called()

                mock_get.assert_called_once()

                mock_sleep.assert_not_called()

    @patch("collectors.sportsdb_collector.time.sleep")
    @patch("collectors.sportsdb_collector.requests.get")
    def test_network_exception_propagation(
        self, mock_get, mock_sleep
    ):

        exception_types = [
            requests.ConnectionError,
            requests.ConnectTimeout,
            requests.ReadTimeout
        ]

        for exception_type in exception_types:

            with self.subTest(
                exception_type=exception_type.__name__
            ):

                mock_get.reset_mock()
                mock_sleep.reset_mock()

                expected_error = exception_type(
                    "Simulated network failure"
                )

                mock_get.side_effect = expected_error

                with self.assertRaises(
                    exception_type
                ) as context:

                    self.collector._request(
                        "all_leagues.php"
                    )

                self.assertIs(
                    context.exception,
                    expected_error
                )

                mock_get.assert_called_once()

                mock_sleep.assert_not_called()

    @patch("collectors.sportsdb_collector.time.sleep")
    @patch("collectors.sportsdb_collector.requests.get")
    def test_invalid_json_propagation(
        self, mock_get, mock_sleep
    ):

        invalid_bodies = {
            "html": b"<html>Server error</html>",
            "empty": b"",
            "incomplete": b'{"events": ['
        }

        for scenario, body in invalid_bodies.items():

            with self.subTest(scenario=scenario):

                mock_get.reset_mock()
                mock_sleep.reset_mock()

                response = requests.Response()
                response.status_code = 200
                response.encoding = "utf-8"
                response._content = body

                mock_get.return_value = response

                with self.assertRaises(
                    requests.exceptions.JSONDecodeError
                ):

                    self.collector._request(
                        "all_leagues.php"
                    )

                mock_get.assert_called_once()

                mock_sleep.assert_not_called()


if __name__ == "__main__":
    unittest.main()
