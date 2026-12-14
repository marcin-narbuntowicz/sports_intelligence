"""Integration tests for the SportsDB retry policy."""

import unittest
from datetime import datetime, timezone
from unittest.mock import Mock, patch, call

import requests

from collectors.exceptions import (
    CollectorError,
    CollectorConfigurationError,
    CollectorNetworkError,
    CollectorHTTPError,
    CollectorResponseError,
    RateLimitError,
)
from collectors.sportsdb_collector import SportsDBCollector
from collectors.retry import parse_retry_after
from config.settings import HttpConfig


class TestSportsDBRetry(unittest.TestCase):

    def setUp(self):
        self.collector = SportsDBCollector()

        self.get_patcher = patch(
            "collectors.sportsdb_collector.requests.get"
        )
        self.sleep_patcher = patch(
            "collectors.sportsdb_collector.time.sleep"
        )

        self.mock_get = self.get_patcher.start()
        self.addCleanup(self.get_patcher.stop)

        self.mock_sleep = self.sleep_patcher.start()
        self.addCleanup(self.sleep_patcher.stop)

    def _create_response(
        self, status_code, headers=None, data=None
    ):
        response = Mock()
        response.status_code = status_code
        response.headers = headers or {}
        response.json.return_value = data

        return response

    def _success_response(self):
        return self._create_response(
            status_code=200,
            data={"events": [{"idEvent": "123"}]},
        )

    def test_connection_error_then_success(self):
        self.mock_get.side_effect = [
            requests.ConnectionError("Simulated failure"),
            self._success_response(),
        ]

        result = self.collector.get_matches("4328")

        self.assertEqual(result, [{"idEvent": "123"}])
        self.assertEqual(self.mock_get.call_count, 2)
        self.mock_sleep.assert_called_once_with(2.0)

    def test_timeout_then_success(self):
        for exception_type in (
            requests.ConnectTimeout,
            requests.ReadTimeout,
        ):
            with self.subTest(exception_type=exception_type):
                self.mock_get.reset_mock()
                self.mock_sleep.reset_mock()

                self.mock_get.side_effect = [
                    exception_type("Simulated timeout"),
                    self._success_response(),
                ]

                result = self.collector.get_matches("4328")

                self.assertEqual(result, [{"idEvent": "123"}])
                self.assertEqual(self.mock_get.call_count, 2)
                self.mock_sleep.assert_called_once_with(2.0)

    def test_server_error_then_success(self):
        failure = self._create_response(503)

        self.mock_get.side_effect = [
            failure,
            self._success_response(),
        ]

        result = self.collector.get_matches("4328")

        self.assertEqual(result, [{"idEvent": "123"}])
        self.assertEqual(self.mock_get.call_count, 2)
        self.mock_sleep.assert_called_once_with(2.0)
        failure.json.assert_not_called()

    def test_mixed_transient_failures(self):
        self.mock_get.side_effect = [
            requests.ConnectionError("Simulated failure"),
            self._create_response(503),
            self._success_response(),
        ]

        result = self.collector.get_matches("4328")

        self.assertEqual(result, [{"idEvent": "123"}])
        self.assertEqual(self.mock_get.call_count, 3)

        self.assertEqual(
            self.mock_sleep.call_args_list,
            [call(2.0), call(4.0)],
        )

    def test_http_date_retry_after(self):
        fixed_now = datetime(
            2026, 12, 14, 12, 0, 0,
            tzinfo=timezone.utc,
        )

        self.mock_get.side_effect = [
            self._create_response(
                429,
                headers={
                    "Retry-After":
                        "Mon, 14 Dec 2026 12:01:00 GMT"
                },
            ),
            self._success_response(),
        ]

        with patch(
            "collectors.sportsdb_collector.parse_retry_after",
            side_effect=lambda value: parse_retry_after(
                value, now=fixed_now
            ),
        ) as mock_parser:
            result = self.collector.get_matches("4328")

        self.assertEqual(result, [{"idEvent": "123"}])
        self.assertEqual(self.mock_get.call_count, 2)
        self.mock_sleep.assert_called_once_with(60.0)

        mock_parser.assert_called_once_with(
            "Mon, 14 Dec 2026 12:01:00 GMT"
        )

    def test_server_error_with_retry_after(self):
        self.mock_get.side_effect = [
            self._create_response(
                503,
                headers={"Retry-After": "30"},
            ),
            self._success_response(),
        ]

        result = self.collector.get_matches("4328")

        self.assertEqual(result, [{"idEvent": "123"}])
        self.assertEqual(self.mock_get.call_count, 2)
        self.mock_sleep.assert_called_once_with(30.0)

    def test_retry_after_exceeds_maximum(self):
        for status_code, exception_type in (
            (429, RateLimitError),
            (503, CollectorHTTPError),
        ):
            with self.subTest(status_code=status_code):
                self.mock_get.reset_mock()
                self.mock_sleep.reset_mock()

                self.mock_get.return_value = (
                    self._create_response(
                        status_code,
                        headers={"Retry-After": "121"},
                    )
                )

                with self.assertRaises(exception_type) as context:
                    self.collector.get_matches("4328")

                error = context.exception

                self.assertEqual(error.status_code, status_code)
                self.assertEqual(error.retry_after, 121.0)
                self.assertEqual(error.attempt, 1)

                self.mock_get.assert_called_once()
                self.mock_sleep.assert_not_called()

    def test_persistent_rate_limit_without_header(self):
        self.mock_get.return_value = self._create_response(429)

        with self.assertRaises(RateLimitError) as context:
            self.collector.get_matches("4328")

        error = context.exception

        self.assertEqual(error.status_code, 429)
        self.assertEqual(error.attempt, 3)
        self.assertIsNone(error.retry_after)
        self.assertEqual(self.mock_get.call_count, 3)

        self.assertEqual(
            self.mock_sleep.call_args_list,
            [call(60.0), call(60.0)],
        )

    def test_unsupported_endpoint(self):
        secret = "TEST_SECRET_NOT_REAL"

        endpoints = [
            "",
            "unknown.php",
            "../all_leagues.php",
            f"all_leagues.php?apiKey={secret}",
            None,
        ]

        for endpoint in endpoints:
            with self.subTest(endpoint=endpoint):
                with self.assertRaises(
                    CollectorConfigurationError
                ) as context:
                    self.collector._request(endpoint)

                error = context.exception

                self.assertEqual(error.endpoint, "request")
                self.assertNotIn(secret, str(error))
                self.assertNotIn(secret, repr(vars(error)))

        self.mock_get.assert_not_called()
        self.mock_sleep.assert_not_called()

    def test_invalid_max_attempts(self):
        for value in (0, -1, True, "3", 1.5, None):
            with self.subTest(value=value):
                with patch.object(
                    HttpConfig, "MAX_ATTEMPTS", value
                ):
                    with self.assertRaises(
                        CollectorConfigurationError
                    ):
                        self.collector.get_matches("4328")

        self.mock_get.assert_not_called()
        self.mock_sleep.assert_not_called()

    def test_single_attempt_configuration(self):
        self.mock_get.side_effect = requests.ConnectionError(
            "Simulated failure"
        )

        with patch.object(HttpConfig, "MAX_ATTEMPTS", 1):
            with self.assertRaises(
                CollectorNetworkError
            ) as context:
                self.collector.get_matches("4328")

        self.assertEqual(context.exception.attempt, 1)
        self.mock_get.assert_called_once()
        self.mock_sleep.assert_not_called()

    def test_retry_then_permanent_error(self):
        self.mock_get.side_effect = [
            self._create_response(503),
            self._create_response(401),
        ]

        with self.assertRaises(CollectorHTTPError) as context:
            self.collector.get_matches("4328")

        error = context.exception

        self.assertEqual(error.status_code, 401)
        self.assertEqual(error.attempt, 2)
        self.assertEqual(self.mock_get.call_count, 2)
        self.mock_sleep.assert_called_once_with(2.0)

    def test_retry_then_invalid_json(self):
        invalid_response = requests.Response()
        invalid_response.status_code = 200
        invalid_response.encoding = "utf-8"
        invalid_response._content = b'{"events": ['

        self.mock_get.side_effect = [
            self._create_response(503),
            invalid_response,
        ]

        with self.assertRaises(
            CollectorResponseError
        ) as context:
            self.collector.get_matches("4328")

        error = context.exception

        self.assertEqual(error.status_code, 200)
        self.assertEqual(error.attempt, 2)
        self.assertIsNone(error.__context__)
        self.assertIsNone(error.__cause__)

        self.assertEqual(self.mock_get.call_count, 2)
        self.mock_sleep.assert_called_once_with(2.0)

    def test_permanent_request_exceptions(self):
        exception_types = (
            requests.exceptions.SSLError,
            requests.exceptions.InvalidURL,
            requests.exceptions.InvalidSchema,
            requests.exceptions.MissingSchema,
            requests.exceptions.InvalidHeader,
        )

        secret = "TEST_SECRET_NOT_REAL"

        for exception_type in exception_types:
            with self.subTest(
                exception_type=exception_type.__name__
            ):
                self.mock_get.reset_mock()
                self.mock_sleep.reset_mock()

                self.mock_get.side_effect = exception_type(
                    f"Simulated failure: {secret}"
                )

                with self.assertRaises(
                    CollectorConfigurationError
                ) as context:
                    self.collector.get_matches("4328")

                error = context.exception

                self.assertEqual(error.provider, "SportsDB")
                self.assertEqual(
                    error.endpoint,
                    "eventsnextleague.php",
                )
                self.assertEqual(error.attempt, 1)
                self.assertIsNone(error.status_code)
                self.assertIsNone(error.retry_after)
                self.assertIsNone(error.__context__)
                self.assertIsNone(error.__cause__)

                self.assertNotIn(secret, str(error))
                self.assertNotIn(secret, repr(vars(error)))

                self.mock_get.assert_called_once()
                self.mock_sleep.assert_not_called()

    def test_unclassified_request_exception(self):
        secret = "TEST_SECRET_NOT_REAL"

        self.mock_get.side_effect = requests.RequestException(
            f"Simulated failure: {secret}"
        )

        with self.assertRaises(CollectorError) as context:
            self.collector.get_matches("4328")

        error = context.exception

        self.assertIs(type(error), CollectorError)
        self.assertEqual(error.provider, "SportsDB")
        self.assertEqual(error.attempt, 1)
        self.assertIsNone(error.__context__)
        self.assertIsNone(error.__cause__)

        self.assertNotIn(secret, str(error))
        self.assertNotIn(secret, repr(vars(error)))

        self.mock_get.assert_called_once()
        self.mock_sleep.assert_not_called()


if __name__ == "__main__":
    unittest.main()
