"""Unit tests for shared HTTP retry and backoff logic."""

import unittest
from datetime import datetime, timedelta, timezone
from math import isinf
from unittest.mock import patch

from collectors.exceptions import (
    CollectorError,
    CollectorConfigurationError,
    CollectorNetworkError,
    CollectorTimeoutError,
    CollectorHTTPError,
    CollectorResponseError,
    RateLimitError,
    QuotaExhaustedError,
)
from collectors.retry import (
    calculate_backoff,
    get_retry_delay,
    parse_retry_after,
    should_retry,
)


class TestParseRetryAfter(unittest.TestCase):
    """Tests for Retry-After header parsing."""

    def setUp(self):
        self.now = datetime(
            2026, 12, 13, 22, 0, 0,
            tzinfo=timezone.utc,
        )

    def test_positive_numeric_delay(self):
        self.assertEqual(parse_retry_after("60"), 60.0)

    def test_zero_numeric_delay(self):
        self.assertEqual(parse_retry_after("0"), 0.0)

    def test_maximum_configured_delay(self):
        self.assertEqual(parse_retry_after("120"), 120.0)

    def test_delay_above_configured_maximum(self):
        self.assertEqual(parse_retry_after("180"), 180.0)

    def test_numeric_delay_with_whitespace(self):
        self.assertEqual(parse_retry_after(" 30 "), 30.0)

    def test_numeric_delay_with_leading_zeros(self):
        self.assertEqual(parse_retry_after("0060"), 60.0)

    def test_large_numeric_delay(self):
        self.assertEqual(
            parse_retry_after("999999999999"),
            999999999999.0,
        )

    def test_extremely_large_numeric_delay(self):
        result = parse_retry_after("9" * 5000)

        self.assertIsNotNone(result)
        self.assertTrue(isinf(result))
        self.assertGreater(result, 0)

    def test_none_value(self):
        self.assertIsNone(parse_retry_after(None))

    def test_empty_string(self):
        self.assertIsNone(parse_retry_after(""))

    def test_whitespace_only(self):
        self.assertIsNone(parse_retry_after("   "))

    def test_invalid_input_types(self):
        for value in (60, 60.0, True, [], {}):
            with self.subTest(value=value):
                self.assertIsNone(parse_retry_after(value))

    def test_negative_numeric_delay(self):
        self.assertIsNone(parse_retry_after("-30"))

    def test_decimal_numeric_delay(self):
        self.assertIsNone(parse_retry_after("2.5"))

    def test_positive_sign_not_supported(self):
        self.assertIsNone(parse_retry_after("+30"))

    def test_scientific_notation_not_supported(self):
        self.assertIsNone(parse_retry_after("1e2"))

    def test_unicode_superscript_digit(self):
        self.assertIsNone(parse_retry_after("²"))

    def test_unicode_fullwidth_digits(self):
        self.assertIsNone(parse_retry_after("１２"))

    def test_invalid_text(self):
        self.assertIsNone(parse_retry_after("invalid"))

    def test_invalid_http_date(self):
        self.assertIsNone(
            parse_retry_after(
                "Sun, 32 Dec 2026 22:00:00 GMT",
                now=self.now,
            )
        )

    def test_future_http_date(self):
        result = parse_retry_after(
            "Sun, 13 Dec 2026 22:01:00 GMT",
            now=self.now,
        )

        self.assertEqual(result, 60.0)

    def test_past_http_date(self):
        result = parse_retry_after(
            "Sun, 13 Dec 2026 21:59:00 GMT",
            now=self.now,
        )

        self.assertEqual(result, 0.0)

    def test_http_date_equal_to_current_time(self):
        result = parse_retry_after(
            "Sun, 13 Dec 2026 22:00:00 GMT",
            now=self.now,
        )

        self.assertEqual(result, 0.0)

    def test_http_date_above_maximum_delay(self):
        result = parse_retry_after(
            "Sun, 13 Dec 2026 22:03:00 GMT",
            now=self.now,
        )

        self.assertEqual(result, 180.0)

    def test_legacy_rfc850_http_date(self):
        result = parse_retry_after(
            "Sunday, 13-Dec-26 22:01:00 GMT",
            now=self.now,
        )

        self.assertEqual(result, 60.0)

    def test_legacy_asctime_http_date(self):
        result = parse_retry_after(
            "Sun Dec 13 22:01:00 2026",
            now=self.now,
        )

        self.assertEqual(result, 60.0)

    def test_timezone_aware_reference_time(self):
        local_now = self.now.astimezone(
            timezone(timedelta(hours=1))
        )

        result = parse_retry_after(
            "Sun, 13 Dec 2026 22:01:00 GMT",
            now=local_now,
        )

        self.assertEqual(result, 60.0)

    def test_naive_reference_time_rejected(self):
        naive_now = self.now.replace(tzinfo=None)

        with self.assertRaises(ValueError):
            parse_retry_after(
                "Sun, 13 Dec 2026 22:01:00 GMT",
                now=naive_now,
            )

    @patch("collectors.retry.datetime")
    def test_default_current_time(self, mock_datetime):
        mock_datetime.now.return_value = self.now

        result = parse_retry_after(
            "Sun, 13 Dec 2026 22:01:00 GMT"
        )

        self.assertEqual(result, 60.0)
        mock_datetime.now.assert_called_once_with(timezone.utc)

    @patch("collectors.retry.parsedate_to_datetime")
    def test_date_parser_returns_none(self, mock_parser):
        mock_parser.return_value = None

        self.assertIsNone(
            parse_retry_after("invalid", now=self.now)
        )

    @patch("collectors.retry.parsedate_to_datetime")
    def test_date_parser_overflow(self, mock_parser):
        mock_parser.side_effect = OverflowError

        self.assertIsNone(
            parse_retry_after("invalid", now=self.now)
        )


class TestCalculateBackoff(unittest.TestCase):
    """Tests for exponential backoff calculation."""

    def test_first_attempt(self):
        self.assertEqual(calculate_backoff(1), 2.0)

    def test_second_attempt(self):
        self.assertEqual(calculate_backoff(2), 4.0)

    def test_third_attempt(self):
        self.assertEqual(calculate_backoff(3), 8.0)

    def test_exponential_growth(self):
        expected_delays = {
            1: 2.0,
            2: 4.0,
            3: 8.0,
            4: 16.0,
            5: 32.0,
            6: 64.0,
        }

        for attempt, expected in expected_delays.items():
            with self.subTest(attempt=attempt):
                self.assertEqual(
                    calculate_backoff(attempt),
                    expected,
                )

    def test_maximum_delay_limit(self):
        self.assertEqual(calculate_backoff(7), 120.0)

    def test_delay_remains_bounded(self):
        self.assertEqual(calculate_backoff(100), 120.0)

    def test_return_type(self):
        self.assertIsInstance(calculate_backoff(1), float)

    def test_zero_attempt_rejected(self):
        with self.assertRaises(ValueError):
            calculate_backoff(0)

    def test_negative_attempt_rejected(self):
        with self.assertRaises(ValueError):
            calculate_backoff(-1)

    def test_invalid_attempt_types(self):
        for attempt in (1.5, "1", None, [], {}):
            with self.subTest(attempt=attempt):
                with self.assertRaises(TypeError):
                    calculate_backoff(attempt)

    def test_boolean_attempt_rejected(self):
        for attempt in (True, False):
            with self.subTest(attempt=attempt):
                with self.assertRaises(TypeError):
                    calculate_backoff(attempt)

    @patch(
        "collectors.retry.HttpConfig.INITIAL_BACKOFF_DELAY",
        5,
    )
    def test_custom_initial_delay(self):
        self.assertEqual(calculate_backoff(1), 5.0)
        self.assertEqual(calculate_backoff(2), 10.0)

    @patch(
        "collectors.retry.HttpConfig.BACKOFF_MULTIPLIER",
        3,
    )
    def test_custom_backoff_multiplier(self):
        self.assertEqual(calculate_backoff(2), 6.0)
        self.assertEqual(calculate_backoff(3), 18.0)

    @patch(
        "collectors.retry.HttpConfig.MAX_RETRY_DELAY",
        10,
    )
    def test_custom_maximum_delay(self):
        self.assertEqual(calculate_backoff(3), 8.0)
        self.assertEqual(calculate_backoff(4), 10.0)
        self.assertEqual(calculate_backoff(5), 10.0)


class TestShouldRetry(unittest.TestCase):
    """Tests for HTTP retry eligibility decisions."""

    def setUp(self):
        self.provider = "Test Provider"
        self.endpoint = "test_endpoint"

    def make_error(self, error_class, **kwargs):
        return error_class(
            self.provider,
            self.endpoint,
            "Test error",
            **kwargs,
        )

    def test_network_error_is_retryable(self):
        error = self.make_error(CollectorNetworkError)

        self.assertTrue(should_retry(error, 1))

    def test_timeout_error_is_retryable(self):
        error = self.make_error(CollectorTimeoutError)

        self.assertTrue(should_retry(error, 1))

    def test_retryable_server_statuses(self):
        for status in (500, 502, 503, 504):
            with self.subTest(status=status):
                error = self.make_error(
                    CollectorHTTPError,
                    status_code=status,
                )

                self.assertTrue(should_retry(error, 1))

    def test_rate_limit_error_is_retryable(self):
        error = self.make_error(
            RateLimitError,
            status_code=429,
        )

        self.assertTrue(should_retry(error, 1))

    def test_generic_http_429_is_retryable(self):
        error = self.make_error(
            CollectorHTTPError,
            status_code=429,
        )

        self.assertTrue(should_retry(error, 1))

    def test_permanent_http_errors_not_retryable(self):
        for status in (400, 401, 403, 404, 405, 422):
            with self.subTest(status=status):
                error = self.make_error(
                    CollectorHTTPError,
                    status_code=status,
                )

                self.assertFalse(should_retry(error, 1))

    def test_non_retryable_server_statuses(self):
        for status in (501, 505):
            with self.subTest(status=status):
                error = self.make_error(
                    CollectorHTTPError,
                    status_code=status,
                )

                self.assertFalse(should_retry(error, 1))

    def test_redirect_statuses_not_retryable(self):
        for status in (301, 302, 307, 308):
            with self.subTest(status=status):
                error = self.make_error(
                    CollectorHTTPError,
                    status_code=status,
                )

                self.assertFalse(should_retry(error, 1))

    def test_http_error_without_status(self):
        error = self.make_error(CollectorHTTPError)

        self.assertFalse(should_retry(error, 1))

    def test_configuration_error_not_retryable(self):
        error = self.make_error(
            CollectorConfigurationError
        )

        self.assertFalse(should_retry(error, 1))

    def test_response_error_not_retryable(self):
        error = self.make_error(
            CollectorResponseError,
            status_code=200,
        )

        self.assertFalse(should_retry(error, 1))

    def test_generic_collector_error_not_retryable(self):
        error = self.make_error(CollectorError)

        self.assertFalse(should_retry(error, 1))

    def test_quota_exhausted_error_not_retryable(self):
        error = self.make_error(
            QuotaExhaustedError,
            status_code=429,
        )

        self.assertFalse(should_retry(error, 1))

    def test_quota_exhausted_without_http_status(self):
        error = self.make_error(QuotaExhaustedError)

        self.assertFalse(should_retry(error, 1))

    def test_second_attempt_is_retryable(self):
        error = self.make_error(CollectorNetworkError)

        self.assertTrue(should_retry(error, 2))

    def test_final_attempt_not_retryable(self):
        error = self.make_error(CollectorNetworkError)

        self.assertFalse(should_retry(error, 3))

    def test_attempt_above_maximum_not_retryable(self):
        error = self.make_error(CollectorNetworkError)

        self.assertFalse(should_retry(error, 4))

    def test_network_retry_disabled(self):
        error = self.make_error(CollectorNetworkError)

        self.assertFalse(
            should_retry(
                error,
                1,
                allow_network_retry=False,
            )
        )

    def test_timeout_retry_disabled(self):
        error = self.make_error(CollectorTimeoutError)

        self.assertFalse(
            should_retry(
                error,
                1,
                allow_network_retry=False,
            )
        )

    def test_server_retry_disabled(self):
        error = self.make_error(
            CollectorHTTPError,
            status_code=503,
        )

        self.assertFalse(
            should_retry(
                error,
                1,
                allow_server_retry=False,
            )
        )

    def test_rate_limit_retry_disabled(self):
        error = self.make_error(
            RateLimitError,
            status_code=429,
        )

        self.assertFalse(
            should_retry(
                error,
                1,
                allow_rate_limit_retry=False,
            )
        )

    def test_rate_limit_policy_independent_of_server_policy(self):
        error = self.make_error(
            RateLimitError,
            status_code=429,
        )

        self.assertTrue(
            should_retry(
                error,
                1,
                allow_server_retry=False,
                allow_rate_limit_retry=True,
            )
        )

    def test_billable_endpoint_policy(self):
        errors = (
            self.make_error(CollectorNetworkError),
            self.make_error(CollectorTimeoutError),
            self.make_error(
                CollectorHTTPError,
                status_code=503,
            ),
            self.make_error(
                RateLimitError,
                status_code=429,
            ),
        )

        for error in errors:
            with self.subTest(error=type(error).__name__):
                self.assertFalse(
                    should_retry(
                        error,
                        1,
                        allow_network_retry=False,
                        allow_server_retry=False,
                        allow_rate_limit_retry=False,
                    )
                )

    def test_zero_attempt_rejected(self):
        error = self.make_error(CollectorNetworkError)

        with self.assertRaises(ValueError):
            should_retry(error, 0)

    def test_negative_attempt_rejected(self):
        error = self.make_error(CollectorNetworkError)

        with self.assertRaises(ValueError):
            should_retry(error, -1)

    def test_invalid_attempt_types(self):
        error = self.make_error(CollectorNetworkError)

        for attempt in (True, False, 1.5, "1", None):
            with self.subTest(attempt=attempt):
                with self.assertRaises(TypeError):
                    should_retry(error, attempt)

    def test_invalid_error_types(self):
        for error in (None, "error", ValueError("error")):
            with self.subTest(error=error):
                with self.assertRaises(TypeError):
                    should_retry(error, 1)

    @patch("collectors.retry.HttpConfig.MAX_ATTEMPTS", 1)
    def test_single_attempt_configuration(self):
        error = self.make_error(CollectorNetworkError)

        self.assertFalse(should_retry(error, 1))

    @patch("collectors.retry.HttpConfig.MAX_ATTEMPTS", 5)
    def test_custom_maximum_attempts(self):
        error = self.make_error(CollectorNetworkError)

        self.assertTrue(should_retry(error, 4))
        self.assertFalse(should_retry(error, 5))


class TestGetRetryDelay(unittest.TestCase):
    """Tests for final retry delay decisions."""

    def make_error(self, error_class, **kwargs):
        return error_class(
            "Test Provider",
            "test_endpoint",
            "Test error",
            **kwargs,
        )

    def test_network_error_uses_backoff(self):
        error = self.make_error(CollectorNetworkError)

        self.assertEqual(get_retry_delay(error, 1), 2.0)

    def test_timeout_error_uses_backoff(self):
        error = self.make_error(CollectorTimeoutError)

        self.assertEqual(get_retry_delay(error, 2), 4.0)

    def test_server_error_uses_backoff(self):
        error = self.make_error(
            CollectorHTTPError,
            status_code=503,
        )

        self.assertEqual(get_retry_delay(error, 1), 2.0)

    def test_rate_limit_uses_default_delay(self):
        error = self.make_error(
            RateLimitError,
            status_code=429,
        )

        self.assertEqual(get_retry_delay(error, 1), 60.0)

    def test_retry_after_has_priority_over_backoff(self):
        error = self.make_error(
            CollectorHTTPError,
            status_code=503,
            retry_after=30.0,
        )

        self.assertEqual(get_retry_delay(error, 1), 30.0)

    def test_retry_after_has_priority_over_default_delay(self):
        error = self.make_error(
            RateLimitError,
            status_code=429,
            retry_after=90.0,
        )

        self.assertEqual(get_retry_delay(error, 1), 90.0)

    def test_retry_after_zero_allows_immediate_retry(self):
        error = self.make_error(
            RateLimitError,
            status_code=429,
            retry_after=0.0,
        )

        result = get_retry_delay(error, 1)

        self.assertIsNotNone(result)
        self.assertEqual(result, 0.0)

    def test_retry_after_equal_to_maximum(self):
        error = self.make_error(
            RateLimitError,
            status_code=429,
            retry_after=120.0,
        )

        self.assertEqual(get_retry_delay(error, 1), 120.0)

    def test_retry_after_above_maximum_prevents_retry(self):
        error = self.make_error(
            RateLimitError,
            status_code=429,
            retry_after=180.0,
        )

        self.assertIsNone(get_retry_delay(error, 1))

    def test_server_retry_after_above_maximum(self):
        error = self.make_error(
            CollectorHTTPError,
            status_code=503,
            retry_after=180.0,
        )

        self.assertIsNone(get_retry_delay(error, 1))

    def test_negative_retry_after_uses_fallback(self):
        error = self.make_error(
            RateLimitError,
            status_code=429,
            retry_after=-10.0,
        )

        self.assertEqual(get_retry_delay(error, 1), 60.0)

    def test_nan_retry_after_uses_fallback(self):
        error = self.make_error(
            RateLimitError,
            status_code=429,
            retry_after=float("nan"),
        )

        self.assertEqual(get_retry_delay(error, 1), 60.0)

    def test_positive_infinity_prevents_retry(self):
        error = self.make_error(
            RateLimitError,
            status_code=429,
            retry_after=float("inf"),
        )

        self.assertIsNone(get_retry_delay(error, 1))

    def test_negative_infinity_uses_fallback(self):
        error = self.make_error(
            RateLimitError,
            status_code=429,
            retry_after=float("-inf"),
        )

        self.assertEqual(get_retry_delay(error, 1), 60.0)

    def test_invalid_server_retry_after_uses_backoff(self):
        error = self.make_error(
            CollectorHTTPError,
            status_code=503,
            retry_after=-5.0,
        )

        self.assertEqual(get_retry_delay(error, 2), 4.0)

    def test_final_attempt_returns_none(self):
        error = self.make_error(CollectorNetworkError)

        self.assertIsNone(get_retry_delay(error, 3))

    def test_final_attempt_ignores_retry_after(self):
        error = self.make_error(
            RateLimitError,
            status_code=429,
            retry_after=60.0,
        )

        self.assertIsNone(get_retry_delay(error, 3))

    def test_permanent_http_error_returns_none(self):
        error = self.make_error(
            CollectorHTTPError,
            status_code=401,
            retry_after=30.0,
        )

        self.assertIsNone(get_retry_delay(error, 1))

    def test_response_error_returns_none(self):
        error = self.make_error(CollectorResponseError)

        self.assertIsNone(get_retry_delay(error, 1))

    def test_quota_exhaustion_returns_none(self):
        error = self.make_error(
            QuotaExhaustedError,
            status_code=429,
            retry_after=60.0,
        )

        self.assertIsNone(get_retry_delay(error, 1))

    def test_network_retry_policy_is_respected(self):
        error = self.make_error(CollectorNetworkError)

        self.assertIsNone(
            get_retry_delay(
                error,
                1,
                allow_network_retry=False,
            )
        )

    def test_server_retry_policy_is_respected(self):
        error = self.make_error(
            CollectorHTTPError,
            status_code=503,
        )

        self.assertIsNone(
            get_retry_delay(
                error,
                1,
                allow_server_retry=False,
            )
        )

    def test_rate_limit_retry_policy_is_respected(self):
        error = self.make_error(
            RateLimitError,
            status_code=429,
        )

        self.assertIsNone(
            get_retry_delay(
                error,
                1,
                allow_rate_limit_retry=False,
            )
        )

    @patch(
        "collectors.retry.HttpConfig.DEFAULT_RETRY_DELAY",
        90,
    )
    def test_custom_default_retry_delay(self):
        error = self.make_error(
            RateLimitError,
            status_code=429,
        )

        self.assertEqual(get_retry_delay(error, 1), 90.0)

    @patch(
        "collectors.retry.HttpConfig.DEFAULT_RETRY_DELAY",
        180,
    )
    def test_default_delay_above_maximum_prevents_retry(self):
        error = self.make_error(
            RateLimitError,
            status_code=429,
        )

        self.assertIsNone(get_retry_delay(error, 1))

    @patch(
        "collectors.retry.HttpConfig.MAX_RETRY_DELAY",
        10,
    )
    def test_custom_maximum_retry_delay(self):
        error = self.make_error(
            RateLimitError,
            status_code=429,
            retry_after=15.0,
        )

        self.assertIsNone(get_retry_delay(error, 1))

    def test_extremely_large_parsed_delay_prevents_retry(self):
        retry_after = parse_retry_after("9" * 5000)

        error = self.make_error(
            RateLimitError,
            status_code=429,
            retry_after=retry_after,
        )

        self.assertIsNone(get_retry_delay(error, 1))

    def test_invalid_attempt_validation_is_propagated(self):
        error = self.make_error(CollectorNetworkError)

        with self.assertRaises(ValueError):
            get_retry_delay(error, 0)

    def test_invalid_error_validation_is_propagated(self):
        with self.assertRaises(TypeError):
            get_retry_delay(None, 1)
