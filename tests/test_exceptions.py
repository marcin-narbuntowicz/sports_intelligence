
"""Unit tests for the collector exception hierarchy."""

import traceback
import unittest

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


class TestCollectorExceptions(unittest.TestCase):
    """Verify exception inheritance, attributes and formatting."""

    def test_base_exception_inheritance(self):
        self.assertTrue(
            issubclass(CollectorError, Exception)
        )

    def test_all_custom_exceptions_inherit_collector_error(self):
        exception_classes = [
            CollectorConfigurationError,
            CollectorNetworkError,
            CollectorTimeoutError,
            CollectorHTTPError,
            CollectorResponseError,
            RateLimitError,
            QuotaExhaustedError,
        ]

        for exception_class in exception_classes:
            with self.subTest(exception=exception_class.__name__):
                self.assertTrue(
                    issubclass(exception_class, CollectorError)
                )

    def test_http_exception_inheritance(self):
        for exception_class in (
            RateLimitError,
            QuotaExhaustedError,
        ):
            with self.subTest(exception=exception_class.__name__):
                self.assertTrue(
                    issubclass(exception_class, CollectorHTTPError)
                )

    def test_network_and_timeout_distinction(self):
        network_error = CollectorNetworkError(
            "SportsDB",
            "all_leagues.php",
            "Connection failed",
        )

        timeout_error = CollectorTimeoutError(
            "SportsDB",
            "all_leagues.php",
            "Request timed out",
        )

        self.assertNotIsInstance(
            network_error,
            CollectorTimeoutError,
        )

        self.assertNotIsInstance(
            timeout_error,
            CollectorNetworkError,
        )

    def test_default_exception_attributes(self):
        error = CollectorError(
            "SportsDB",
            "all_leagues.php",
            "Request failed",
        )

        self.assertEqual(error.provider, "SportsDB")
        self.assertEqual(error.endpoint, "all_leagues.php")
        self.assertEqual(error.message, "Request failed")
        self.assertIsNone(error.status_code)
        self.assertIsNone(error.retry_after)
        self.assertIsNone(error.attempt)

    def test_all_structured_attributes(self):
        error = RateLimitError(
            "Odds API",
            "sports/odds",
            "Rate limit reached",
            status_code=429,
            retry_after=60.0,
            attempt=2,
        )

        self.assertEqual(error.provider, "Odds API")
        self.assertEqual(error.endpoint, "sports/odds")
        self.assertEqual(error.message, "Rate limit reached")
        self.assertEqual(error.status_code, 429)
        self.assertEqual(error.retry_after, 60.0)
        self.assertEqual(error.attempt, 2)

    def test_basic_exception_message(self):
        error = CollectorError(
            "SportsDB",
            "all_leagues.php",
            "Request failed",
        )

        self.assertEqual(
            str(error),
            "SportsDB | all_leagues.php | Request failed",
        )

    def test_complete_exception_message(self):
        error = RateLimitError(
            "Odds API",
            "sports/odds",
            "Rate limit reached",
            status_code=429,
            retry_after=60.0,
            attempt=2,
        )

        self.assertEqual(
            str(error),
            "Odds API | sports/odds | Rate limit reached"
            " | HTTP 429 | Retry-After: 60s | Attempt: 2",
        )

    def test_http_status_formatting(self):
        error = CollectorHTTPError(
            "SportsDB",
            "all_leagues.php",
            "Service unavailable",
            status_code=503,
        )

        self.assertIn("HTTP 503", str(error))
        self.assertNotIn("Retry-After", str(error))
        self.assertNotIn("Attempt:", str(error))

    def test_retry_after_formatting(self):
        error = RateLimitError(
            "SportsDB",
            "all_leagues.php",
            "Rate limit reached",
            retry_after=120.0,
        )

        self.assertIn("Retry-After: 120s", str(error))

    def test_fractional_retry_after_formatting(self):
        error = RateLimitError(
            "SportsDB",
            "all_leagues.php",
            "Rate limit reached",
            retry_after=2.5,
        )

        self.assertIn("Retry-After: 2.5s", str(error))

    def test_zero_retry_after_preservation(self):
        error = RateLimitError(
            "SportsDB",
            "all_leagues.php",
            "Rate limit reached",
            retry_after=0.0,
        )

        self.assertEqual(error.retry_after, 0.0)
        self.assertIn("Retry-After: 0s", str(error))

    def test_attempt_formatting(self):
        error = CollectorTimeoutError(
            "Odds API",
            "sports",
            "Request timed out",
            attempt=3,
        )

        self.assertIn("Attempt: 3", str(error))
        self.assertNotIn("HTTP", str(error))

    def test_keyword_only_argument_enforcement(self):
        with self.assertRaises(TypeError):
            CollectorHTTPError(
                "SportsDB",
                "all_leagues.php",
                "Service unavailable",
                503,
            )

    def test_base_exception_catch_mechanism(self):
        with self.assertRaises(CollectorError) as context:
            raise CollectorTimeoutError(
                "Odds API",
                "sports",
                "Request timed out",
            )

        self.assertIsInstance(
            context.exception,
            CollectorTimeoutError,
        )

    def test_specific_exception_catch_mechanism(self):
        with self.assertRaises(CollectorHTTPError) as context:
            raise RateLimitError(
                "SportsDB",
                "all_leagues.php",
                "Rate limit reached",
                status_code=429,
            )

        self.assertIsInstance(
            context.exception,
            RateLimitError,
        )

        self.assertEqual(
            context.exception.status_code,
            429,
        )

    def test_quota_exhaustion_without_http_response(self):
        error = QuotaExhaustedError(
            "Odds API",
            "sports/odds",
            "Insufficient API quota",
        )

        self.assertIsNone(error.status_code)
        self.assertIsNone(error.attempt)
        self.assertNotIn("HTTP", str(error))
        self.assertIn("Insufficient API quota", str(error))

    def test_rate_limit_with_http_response(self):
        error = RateLimitError(
            "Odds API",
            "sports/odds",
            "Rate limit reached",
            status_code=429,
            retry_after=30.0,
            attempt=1,
        )

        self.assertEqual(error.status_code, 429)
        self.assertEqual(error.retry_after, 30.0)
        self.assertEqual(error.attempt, 1)

    def test_exception_instance_independence(self):
        first_error = CollectorHTTPError(
            "SportsDB",
            "all_leagues.php",
            "Service unavailable",
            status_code=503,
            attempt=1,
        )

        second_error = CollectorHTTPError(
            "Odds API",
            "sports",
            "Unauthorized",
            status_code=401,
            attempt=2,
        )

        self.assertEqual(first_error.status_code, 503)
        self.assertEqual(second_error.status_code, 401)
        self.assertEqual(first_error.attempt, 1)
        self.assertEqual(second_error.attempt, 2)
        self.assertNotEqual(
            first_error.provider,
            second_error.provider,
        )

    def test_standard_traceback_formatting(self):
        try:
            raise CollectorHTTPError(
                "Odds API",
                "sports",
                "Service unavailable",
                status_code=503,
                attempt=1,
            )

        except CollectorHTTPError:
            formatted_traceback = traceback.format_exc()

        self.assertIn(
            "CollectorHTTPError",
            formatted_traceback,
        )

        self.assertIn(
            "Odds API | sports | Service unavailable"
            " | HTTP 503 | Attempt: 1",
            formatted_traceback,
        )


if __name__ == "__main__":
    unittest.main()
