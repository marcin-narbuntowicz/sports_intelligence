"""Tests for endpoint-specific retry behaviour in OddsCollector."""

import traceback
import unittest

from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from unittest.mock import Mock, call, patch

import requests

from collectors.exceptions import (
    CollectorError,
    CollectorConfigurationError,
    CollectorNetworkError,
    CollectorTimeoutError,
    CollectorHTTPError,
    CollectorResponseError,
    RateLimitError,
)
from collectors.odds_collector import OddsCollector
from config.settings import HttpConfig, OddsAPIConfig


class TestOddsRetry(unittest.TestCase):

    def setUp(self):
        self.api_key_patcher = patch.object(
            OddsAPIConfig,
            "API_KEY",
            "test_api_key",
        )
        self.api_key_patcher.start()
        self.addCleanup(self.api_key_patcher.stop)

        self.http_patcher = patch(
            "collectors.odds_collector.requests.get"
        )
        self.mock_get = self.http_patcher.start()
        self.addCleanup(self.http_patcher.stop)

        self.sleep_patcher = patch(
            "collectors.odds_collector.time.sleep"
        )
        self.mock_sleep = self.sleep_patcher.start()
        self.addCleanup(self.sleep_patcher.stop)

        self.collector = OddsCollector()

    @staticmethod
    def _make_response(
        status_code=200,
        data=None,
        headers=None,
    ):
        response = Mock()
        response.status_code = status_code
        response.headers = (
            {} if headers is None else headers
        )
        response.json.return_value = (
            [] if data is None else data
        )

        return response

    def test_free_endpoint_success_without_retry(self):
        expected_data = [
            {"key": "soccer_epl"}
        ]

        self.mock_get.return_value = self._make_response(
            data=expected_data,
        )

        result = self.collector.get_sports()

        self.assertEqual(result, expected_data)
        self.mock_get.assert_called_once()
        self.mock_sleep.assert_not_called()

    def test_free_endpoint_connection_recovery(self):
        expected_data = [
            {"key": "soccer_epl"}
        ]

        self.mock_get.side_effect = [
            requests.ConnectionError("Connection failed"),
            self._make_response(data=expected_data),
        ]

        result = self.collector.get_sports()

        self.assertEqual(result, expected_data)
        self.assertEqual(self.mock_get.call_count, 2)
        self.mock_sleep.assert_called_once_with(2.0)

    def test_free_endpoint_timeout_recovery(self):
        expected_data = [
            {"key": "soccer_epl"}
        ]

        self.mock_get.side_effect = [
            requests.Timeout("Request timed out"),
            self._make_response(data=expected_data),
        ]

        result = self.collector.get_sports()

        self.assertEqual(result, expected_data)
        self.assertEqual(self.mock_get.call_count, 2)
        self.mock_sleep.assert_called_once_with(2.0)

    def test_free_endpoint_server_error_recovery(self):
        for status_code in (500, 502, 503, 504):
            with self.subTest(status_code=status_code):
                self.mock_get.reset_mock()
                self.mock_sleep.reset_mock()

                failed_response = self._make_response(
                    status_code=status_code,
                )

                self.mock_get.side_effect = [
                    failed_response,
                    self._make_response(),
                ]

                result = self.collector.get_sports()

                self.assertEqual(result, [])
                self.assertEqual(self.mock_get.call_count, 2)
                self.mock_sleep.assert_called_once_with(2.0)

                failed_response.json.assert_not_called()

    def test_free_endpoint_exhausted_attempts(self):
        self.mock_get.side_effect = requests.ConnectionError(
            "Persistent connection failure"
        )

        with self.assertRaises(
            CollectorNetworkError
        ) as context:
            self.collector.get_sports()

        error = context.exception

        self.assertEqual(error.attempt, 3)
        self.assertEqual(error.endpoint, "sports")
        self.assertEqual(self.mock_get.call_count, 3)

        self.assertEqual(
            self.mock_sleep.call_args_list,
            [call(2.0), call(4.0)],
        )

    def test_free_endpoint_numeric_retry_after(self):
        self.mock_get.side_effect = [
            self._make_response(
                status_code=503,
                headers={"Retry-After": "30"},
            ),
            self._make_response(),
        ]

        result = self.collector.get_sports()

        self.assertEqual(result, [])
        self.assertEqual(self.mock_get.call_count, 2)
        self.mock_sleep.assert_called_once_with(30.0)

    def test_free_endpoint_excessive_retry_after(self):
        self.mock_get.return_value = self._make_response(
            status_code=503,
            headers={"Retry-After": "180"},
        )

        with self.assertRaises(
            CollectorHTTPError
        ) as context:
            self.collector.get_sports()

        error = context.exception

        self.assertEqual(error.status_code, 503)
        self.assertEqual(error.retry_after, 180.0)
        self.assertEqual(error.attempt, 1)

        self.mock_get.assert_called_once()
        self.mock_sleep.assert_not_called()

    def test_free_endpoint_http_date_retry_after(self):
        fixed_now = datetime(
            2026, 12, 14, 12, 0, 0,
            tzinfo=timezone.utc,
        )

        retry_at = fixed_now + timedelta(seconds=45)

        retry_after_header = format_datetime(
            retry_at,
            usegmt=True,
        )

        self.mock_get.side_effect = [
            self._make_response(
                status_code=503,
                headers={
                    "Retry-After": retry_after_header,
                },
            ),
            self._make_response(),
        ]

        with patch("collectors.retry.datetime") as mock_datetime:
            mock_datetime.now.return_value = fixed_now

            result = self.collector.get_sports()

        self.assertEqual(result, [])
        self.assertEqual(self.mock_get.call_count, 2)
        self.mock_sleep.assert_called_once_with(45.0)

    def test_free_endpoint_rate_limit_without_retry(self):
        self.mock_get.return_value = self._make_response(
            status_code=429,
            headers={"Retry-After": "60"},
        )

        with self.assertRaises(
            RateLimitError
        ) as context:
            self.collector.get_sports()

        error = context.exception

        self.assertEqual(error.status_code, 429)
        self.assertEqual(error.retry_after, 60.0)
        self.assertEqual(error.endpoint, "sports")
        self.assertEqual(error.attempt, 1)

        self.mock_get.assert_called_once()
        self.mock_sleep.assert_not_called()

    def test_free_endpoint_permanent_http_errors(self):
        for status_code in (301, 302, 400, 401, 403, 404):
            with self.subTest(status_code=status_code):
                self.mock_get.reset_mock()
                self.mock_sleep.reset_mock()

                response = self._make_response(
                    status_code=status_code,
                )

                self.mock_get.return_value = response

                with self.assertRaises(
                    CollectorHTTPError
                ) as context:
                    self.collector.get_sports()

                error = context.exception

                self.assertEqual(
                    error.status_code,
                    status_code,
                )
                self.assertEqual(error.attempt, 1)

                self.mock_get.assert_called_once()
                self.mock_sleep.assert_not_called()

                if 400 <= status_code < 500:
                    response.json.assert_called_once()
                else:
                    response.json.assert_not_called()

    def test_free_endpoint_invalid_json_without_retry(self):
        response = self._make_response()

        response.json.side_effect = (
            requests.exceptions.JSONDecodeError(
                "Invalid JSON",
                "invalid",
                0,
            )
        )

        self.mock_get.return_value = response

        with self.assertRaises(
            CollectorResponseError
        ) as context:
            self.collector.get_sports()

        error = context.exception

        self.assertEqual(error.status_code, 200)
        self.assertEqual(error.attempt, 1)
        self.assertEqual(error.endpoint, "sports")

        self.mock_get.assert_called_once()
        self.mock_sleep.assert_not_called()
        response.json.assert_called_once()

    def test_billable_endpoint_network_errors(self):
        scenarios = (
            (
                requests.ConnectionError,
                CollectorNetworkError,
            ),
            (
                requests.Timeout,
                CollectorTimeoutError,
            ),
        )

        for source_type, expected_type in scenarios:
            with self.subTest(exception=source_type.__name__):
                self.mock_get.reset_mock()
                self.mock_sleep.reset_mock()

                self.mock_get.side_effect = source_type(
                    "Communication failure"
                )

                with self.assertRaises(
                    expected_type
                ) as context:
                    self.collector.get_odds("soccer_epl")

                error = context.exception

                self.assertEqual(error.attempt, 1)
                self.assertEqual(
                    error.endpoint,
                    "sports/odds",
                )

                self.mock_get.assert_called_once()
                self.mock_sleep.assert_not_called()

    def test_billable_endpoint_server_errors(self):
        for status_code in (500, 502, 503, 504):
            with self.subTest(status_code=status_code):
                self.mock_get.reset_mock()
                self.mock_sleep.reset_mock()

                response = self._make_response(
                    status_code=status_code,
                    headers={"Retry-After": "30"},
                )

                self.mock_get.return_value = response

                with self.assertRaises(
                    CollectorHTTPError
                ) as context:
                    self.collector.get_odds("soccer_epl")

                error = context.exception

                self.assertEqual(
                    error.status_code,
                    status_code,
                )
                self.assertEqual(error.attempt, 1)
                self.assertEqual(error.retry_after, 30.0)
                self.assertEqual(
                    error.endpoint,
                    "sports/odds",
                )

                self.mock_get.assert_called_once()
                self.mock_sleep.assert_not_called()
                response.json.assert_not_called()

    def test_billable_endpoint_rate_limit_without_retry(self):
        self.mock_get.return_value = self._make_response(
            status_code=429,
            headers={
                "Retry-After": "60",
                "x-requests-remaining": "100",
                "x-requests-used": "400",
            },
        )

        with self.assertRaises(
            RateLimitError
        ) as context:
            self.collector.get_odds("soccer_epl")

        error = context.exception

        self.assertEqual(error.status_code, 429)
        self.assertEqual(error.retry_after, 60.0)
        self.assertEqual(error.attempt, 1)
        self.assertEqual(error.endpoint, "sports/odds")

        self.assertEqual(
            self.collector.requests_remaining,
            100,
        )
        self.assertEqual(
            self.collector.requests_used,
            400,
        )

        self.mock_get.assert_called_once()
        self.mock_sleep.assert_not_called()

    def test_tls_failure_without_retry(self):
        self.mock_get.side_effect = (
            requests.exceptions.SSLError(
                "Certificate verification failed"
            )
        )

        with self.assertRaises(
            CollectorConfigurationError
        ) as context:
            self.collector.get_sports()

        error = context.exception

        self.assertEqual(error.attempt, 1)
        self.assertEqual(error.endpoint, "sports")
        self.assertIn(
            "TLS connection verification failed",
            str(error),
        )

        self.mock_get.assert_called_once()
        self.mock_sleep.assert_not_called()

    def test_invalid_http_configuration_without_retry(self):
        exception_types = (
            requests.exceptions.InvalidURL,
            requests.exceptions.InvalidSchema,
            requests.exceptions.MissingSchema,
            requests.exceptions.InvalidHeader,
        )

        for exception_type in exception_types:
            with self.subTest(
                exception=exception_type.__name__
            ):
                self.mock_get.reset_mock()
                self.mock_sleep.reset_mock()

                self.mock_get.side_effect = exception_type(
                    "Invalid request configuration"
                )

                with self.assertRaises(
                    CollectorConfigurationError
                ) as context:
                    self.collector.get_sports()

                error = context.exception

                self.assertEqual(error.attempt, 1)
                self.assertIn(
                    "Invalid HTTP request configuration",
                    str(error),
                )

                self.mock_get.assert_called_once()
                self.mock_sleep.assert_not_called()

    def test_generic_request_exception_without_retry(self):
        self.mock_get.side_effect = requests.RequestException(
            "Unexpected HTTP request failure"
        )

        with self.assertRaises(
            CollectorError
        ) as context:
            self.collector.get_sports()

        error = context.exception

        self.assertIs(type(error), CollectorError)
        self.assertEqual(error.attempt, 1)
        self.assertEqual(error.endpoint, "sports")
        self.assertIn(
            "Non-retryable HTTP request failure",
            str(error),
        )

        self.mock_get.assert_called_once()
        self.mock_sleep.assert_not_called()

    def test_invalid_max_attempts(self):
        invalid_values = (
            0,
            -1,
            1.5,
            "3",
            None,
            True,
            False,
        )

        for value in invalid_values:
            with self.subTest(value=value):
                with patch.object(
                    HttpConfig,
                    "MAX_ATTEMPTS",
                    value,
                ):
                    with self.assertRaises(
                        CollectorConfigurationError
                    ) as context:
                        self.collector.get_sports()

                error = context.exception

                self.assertEqual(
                    error.endpoint,
                    "configuration",
                )
                self.assertIn(
                    "MAX_ATTEMPTS must be a positive integer",
                    str(error),
                )

                self.mock_get.assert_not_called()
                self.mock_sleep.assert_not_called()

    def test_unsupported_endpoint(self):
        invalid_endpoints = (
            "",
            None,
            123,
            "unknown",
            "sports/",
            "sports/soccer_epl",
            "sports/soccer_epl/odds?apiKey=secret",
            "sports/../odds",
            "https://example.com",
        )

        for endpoint in invalid_endpoints:
            with self.subTest(endpoint=endpoint):
                with self.assertRaises(
                    CollectorConfigurationError
                ) as context:
                    self.collector._request(endpoint)

                error = context.exception

                self.assertEqual(
                    error.endpoint,
                    "request",
                )
                self.assertIn(
                    "Unsupported Odds API endpoint",
                    str(error),
                )

                self.mock_get.assert_not_called()
                self.mock_sleep.assert_not_called()

    def test_invalid_sport_key_format(self):
        invalid_sport_keys = (
            "",
            " ",
            None,
            123,
            True,
            " soccer_epl",
            "soccer_epl ",
            "soccer/epl",
            "soccer_epl?apiKey=secret",
            "SOCCER_EPL",
            "soccer-epl",
            "soccer_ł",
            "soccer_epl\n",
        )

        for sport_key in invalid_sport_keys:
            with self.subTest(sport_key=sport_key):
                with self.assertRaises(
                    CollectorConfigurationError
                ) as context:
                    self.collector.get_odds(sport_key)

                error = context.exception

                self.assertEqual(
                    error.endpoint,
                    "sports/odds",
                )

                self.mock_get.assert_not_called()
                self.mock_sleep.assert_not_called()

    def test_quota_update_between_attempts(self):
        failed_response = self._make_response(
            status_code=503,
            headers={
                "x-requests-remaining": "400",
                "x-requests-used": "100",
                "x-requests-last": "0",
            },
        )

        successful_response = self._make_response(
            headers={
                "x-requests-remaining": "399",
                "x-requests-used": "101",
                "x-requests-last": "0",
            },
        )

        self.mock_get.side_effect = [
            failed_response,
            successful_response,
        ]

        def verify_intermediate_quota(delay):
            self.assertEqual(delay, 2.0)

            self.assertEqual(
                self.collector.requests_remaining,
                400,
            )
            self.assertEqual(
                self.collector.requests_used,
                100,
            )
            self.assertEqual(
                self.collector.last_request_cost,
                0,
            )

        self.mock_sleep.side_effect = (
            verify_intermediate_quota
        )

        result = self.collector.get_sports()

        self.assertEqual(result, [])

        self.assertEqual(
            self.collector.requests_remaining,
            399,
        )
        self.assertEqual(
            self.collector.requests_used,
            101,
        )
        self.assertEqual(
            self.collector.last_request_cost,
            0,
        )

        self.assertEqual(self.mock_get.call_count, 2)
        self.mock_sleep.assert_called_once_with(2.0)

    def test_sensitive_endpoint_context(self):
        sensitive_value = self.collector.api_key

        self.mock_get.side_effect = (
            requests.ConnectionError(
                f"Request failed: {sensitive_value}"
            )
        )

        try:
            self.collector.get_odds(sensitive_value)

        except CollectorNetworkError as error:
            self.assertEqual(
                error.endpoint,
                "sports/odds",
            )
            self.assertEqual(error.attempt, 1)

            self.assertNotIn(
                sensitive_value,
                str(error),
            )
            self.assertNotIn(
                sensitive_value,
                repr(error),
            )

            self.assertIsNotNone(error.__traceback__)

            formatted_traceback = "".join(
                traceback.format_exception(
                    type(error),
                    error,
                    error.__traceback__,
                )
            )

            self.assertNotIn(
                sensitive_value,
                formatted_traceback,
            )

            self.assertIsNone(error.__cause__)
            self.assertIsNone(error.__context__)

        else:
            self.fail(
                "CollectorNetworkError was not raised."
            )

        self.mock_get.assert_called_once()
        self.mock_sleep.assert_not_called()