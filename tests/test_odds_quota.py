"""Automated tests for Odds API quota protection."""

import sys
import unittest
from datetime import datetime, timezone
from unittest.mock import Mock, patch

import requests

from collectors.exceptions import (
    CollectorNetworkError,
    CollectorTimeoutError,
    CollectorHTTPError,
    CollectorResponseError,
    QuotaExhaustedError,
    RateLimitError,
)
from collectors.odds_collector import OddsCollector
from config.settings import HttpConfig, OddsAPIConfig


class TestOddsQuota(unittest.TestCase):
    """Verify quota state management and protection."""

    def setUp(self) -> None:
        api_key_patcher = patch.object(
            OddsAPIConfig,
            "API_KEY",
            "test_api_key",
        )

        api_key_patcher.start()
        self.addCleanup(api_key_patcher.stop)

        self.collector = OddsCollector()

    def test_initial_quota_state(self) -> None:
        """QST-001: Initial quota state is unknown."""

        self.assertIsNone(self.collector.requests_remaining)
        self.assertIsNone(self.collector.requests_used)
        self.assertIsNone(self.collector.last_request_cost)
        self.assertIsNone(self.collector.quota_updated_at)
        self.assertTrue(self.collector.quota_is_stale)
        self.assertFalse(self.collector.quota_exhausted)

    def test_parse_valid_quota_headers(self) -> None:
        """QST-002: Accept valid quota header values."""

        test_cases = [
            ("0", 0),
            ("1", 1),
            ("498", 498),
            ("500", 500),
            (" 100 ", 100),
            ("001", 1),
            ("999999999", 999999999),
        ]

        for value, expected in test_cases:
            with self.subTest(value=value):
                result = self.collector._parse_quota_header(value)

                self.assertEqual(result, expected)
                self.assertIs(type(result), int)

    def test_parse_invalid_quota_headers(self) -> None:
        """QST-003: Reject invalid quota header values."""

        test_cases = [
            None,
            "",
            " ",
            "abc",
            "-1",
            "+1",
            "1.5",
            "1e3",
            "1_000",
            "１２３",
            "١٢٣",
            True,
            False,
            0,
            100,
            3.9,
            [],
            {},
            b"100",
        ]

        for value in test_cases:
            with self.subTest(value=value):
                result = self.collector._parse_quota_header(value)

                self.assertIsNone(result)


    def test_valid_quota_update(self) -> None:
        """QST-004: Update all quota attributes."""

        self.collector._update_quota({
            "x-requests-remaining": "498",
            "x-requests-used": "2",
            "x-requests-last": "1",
        })

        self.assertEqual(self.collector.requests_remaining, 498)
        self.assertEqual(self.collector.requests_used, 2)
        self.assertEqual(self.collector.last_request_cost, 1)
        self.assertIsNotNone(self.collector.quota_updated_at)
        self.assertFalse(self.collector.quota_is_stale)
        self.assertFalse(self.collector.quota_exhausted)

    def test_quota_timestamp_is_utc(self) -> None:
        """QST-005: Store a timezone-aware UTC timestamp."""

        before = datetime.now(timezone.utc)

        self.collector._update_quota({
            "x-requests-remaining": "498",
        })

        after = datetime.now(timezone.utc)
        updated_at = self.collector.quota_updated_at

        self.assertIsInstance(updated_at, datetime)
        self.assertEqual(updated_at.tzinfo, timezone.utc)
        self.assertLessEqual(before, updated_at)
        self.assertLessEqual(updated_at, after)

    def test_missing_quota_headers(self) -> None:
        """QST-006: Preserve values when headers are missing."""

        self.collector._update_quota({
            "x-requests-remaining": "498",
            "x-requests-used": "2",
            "x-requests-last": "1",
        })

        previous_timestamp = self.collector.quota_updated_at

        self.collector._update_quota({})

        self.assertEqual(self.collector.requests_remaining, 498)
        self.assertEqual(self.collector.requests_used, 2)
        self.assertEqual(self.collector.last_request_cost, 1)
        self.assertEqual(
            self.collector.quota_updated_at,
            previous_timestamp,
        )
        self.assertTrue(self.collector.quota_is_stale)
        self.assertFalse(self.collector.quota_exhausted)

    def test_invalid_quota_headers(self) -> None:
        """QST-007: Preserve values when headers are invalid."""

        self.collector._update_quota({
            "x-requests-remaining": "498",
            "x-requests-used": "2",
            "x-requests-last": "1",
        })

        previous_timestamp = self.collector.quota_updated_at

        self.collector._update_quota({
            "x-requests-remaining": "-1",
            "x-requests-used": "invalid",
            "x-requests-last": True,
        })

        self.assertEqual(self.collector.requests_remaining, 498)
        self.assertEqual(self.collector.requests_used, 2)
        self.assertEqual(self.collector.last_request_cost, 1)
        self.assertEqual(
            self.collector.quota_updated_at,
            previous_timestamp,
        )
        self.assertTrue(self.collector.quota_is_stale)
        self.assertFalse(self.collector.quota_exhausted)

    def test_partial_quota_update(self) -> None:
        """QST-008: Update only valid quota headers."""

        self.collector._update_quota({
            "x-requests-remaining": "498",
            "x-requests-used": "2",
            "x-requests-last": "1",
        })

        previous_timestamp = self.collector.quota_updated_at

        self.collector._update_quota({
            "x-requests-used": "3",
            "x-requests-last": "invalid",
        })

        self.assertEqual(self.collector.requests_remaining, 498)
        self.assertEqual(self.collector.requests_used, 3)
        self.assertEqual(self.collector.last_request_cost, 1)
        self.assertEqual(
            self.collector.quota_updated_at,
            previous_timestamp,
        )
        self.assertTrue(self.collector.quota_is_stale)

        self.collector._update_quota({
            "x-requests-remaining": "497",
        })

        self.assertEqual(self.collector.requests_remaining, 497)
        self.assertEqual(self.collector.requests_used, 3)
        self.assertEqual(self.collector.last_request_cost, 1)
        self.assertFalse(self.collector.quota_is_stale)

    def test_zero_remaining_quota(self) -> None:
        """QST-009: Detect exhausted quota."""

        self.collector._update_quota({
            "x-requests-remaining": "0",
            "x-requests-used": "500",
            "x-requests-last": "1",
        })

        self.assertEqual(self.collector.requests_remaining, 0)
        self.assertEqual(self.collector.requests_used, 500)
        self.assertEqual(self.collector.last_request_cost, 1)
        self.assertTrue(self.collector.quota_exhausted)
        self.assertFalse(self.collector.quota_is_stale)

    def test_missing_headers_after_exhaustion(self) -> None:
        """QST-010: Preserve exhausted state without new quota."""

        self.collector._update_quota({
            "x-requests-remaining": "0",
        })

        previous_timestamp = self.collector.quota_updated_at

        for headers in (
            {},
            {"x-requests-remaining": "invalid"},
            {"x-requests-used": "500"},
        ):
            with self.subTest(headers=headers):
                self.collector._update_quota(headers)

                self.assertEqual(
                    self.collector.requests_remaining,
                    0,
                )
                self.assertTrue(self.collector.quota_exhausted)
                self.assertTrue(self.collector.quota_is_stale)
                self.assertEqual(
                    self.collector.quota_updated_at,
                    previous_timestamp,
                )

    def test_quota_renewal(self) -> None:
        """QST-011: Clear exhaustion after valid quota renewal."""

        self.collector._update_quota({
            "x-requests-remaining": "0",
            "x-requests-used": "500",
        })

        self.assertTrue(self.collector.quota_exhausted)

        self.collector._update_quota({
            "x-requests-remaining": "500",
            "x-requests-used": "0",
            "x-requests-last": "0",
        })

        self.assertEqual(self.collector.requests_remaining, 500)
        self.assertEqual(self.collector.requests_used, 0)
        self.assertEqual(self.collector.last_request_cost, 0)
        self.assertFalse(self.collector.quota_exhausted)
        self.assertFalse(self.collector.quota_is_stale)

    def test_mark_quota_stale(self) -> None:
        """QST-012: Mark quota stale without losing information."""

        for remaining in (498, 0):
            with self.subTest(remaining=remaining):
                self.collector._update_quota({
                    "x-requests-remaining": str(remaining),
                    "x-requests-used": str(500 - remaining),
                    "x-requests-last": "1",
                })

                previous_timestamp = self.collector.quota_updated_at

                self.collector._mark_quota_stale()

                self.assertTrue(self.collector.quota_is_stale)
                self.assertEqual(
                    self.collector.requests_remaining,
                    remaining,
                )
                self.assertEqual(
                    self.collector.requests_used,
                    500 - remaining,
                )
                self.assertEqual(self.collector.last_request_cost, 1)
                self.assertEqual(
                    self.collector.quota_updated_at,
                    previous_timestamp,
                )
                self.assertEqual(
                    self.collector.quota_exhausted,
                    remaining == 0,
                )


    @patch("collectors.odds_collector.requests.get")
    def test_quota_stale_after_network_failure(
        self,
        mock_get,
    ) -> None:
        """QST-013: Preserve quota after a network failure."""

        self.collector._update_quota({
            "x-requests-remaining": "498",
            "x-requests-used": "2",
            "x-requests-last": "1",
        })

        previous_timestamp = self.collector.quota_updated_at

        mock_get.side_effect = requests.exceptions.ConnectionError(
            "Simulated connection failure"
        )

        with self.assertRaises(CollectorNetworkError):
            self.collector.get_odds("soccer_epl")

            self.assertTrue(self.collector.quota_is_stale)
            self.assertFalse(self.collector.quota_exhausted)
            self.assertEqual(self.collector.requests_remaining, 498)
            self.assertEqual(self.collector.requests_used, 2)
            self.assertEqual(self.collector.last_request_cost, 1)
            self.assertEqual(
            self.collector.quota_updated_at,
            previous_timestamp,
        )

        mock_get.assert_called_once()

    @patch("collectors.odds_collector.requests.get")
    def test_quota_stale_after_timeout(
        self,
        mock_get,
    ) -> None:
        """QST-014: Preserve quota after a timeout."""

        self.collector._update_quota({
            "x-requests-remaining": "498",
            "x-requests-used": "2",
            "x-requests-last": "1",
        })

        previous_timestamp = self.collector.quota_updated_at

        mock_get.side_effect = requests.exceptions.Timeout(
            "Simulated timeout"
        )

        with self.assertRaises(CollectorTimeoutError):
            self.collector.get_odds("soccer_epl")

        self.assertTrue(self.collector.quota_is_stale)
        self.assertFalse(self.collector.quota_exhausted)
        self.assertEqual(self.collector.requests_remaining, 498)
        self.assertEqual(self.collector.requests_used, 2)
        self.assertEqual(self.collector.last_request_cost, 1)
        self.assertEqual(
            self.collector.quota_updated_at,
            previous_timestamp,
        )

        mock_get.assert_called_once()

    @patch("collectors.odds_collector.requests.get")
    def test_quota_update_after_http_error(
        self,
        mock_get,
    ) -> None:
        """QST-015: Update quota even after an HTTP error."""

        response = Mock()
        response.status_code = 503
        response.headers = {
            "x-requests-remaining": "497",
            "x-requests-used": "3",
            "x-requests-last": "1",
        }

        mock_get.return_value = response

        with self.assertRaises(CollectorHTTPError):
            self.collector.get_odds("soccer_epl")

        self.assertEqual(self.collector.requests_remaining, 497)
        self.assertEqual(self.collector.requests_used, 3)
        self.assertEqual(self.collector.last_request_cost, 1)
        self.assertIsNotNone(self.collector.quota_updated_at)
        self.assertFalse(self.collector.quota_is_stale)
        self.assertFalse(self.collector.quota_exhausted)

        mock_get.assert_called_once()
        response.json.assert_not_called()

    @patch("collectors.odds_collector.requests.get")
    def test_quota_update_after_invalid_json(
        self,
        mock_get,
    ) -> None:
        """QST-016: Update quota before decoding JSON."""

        response = Mock()
        response.status_code = 200
        response.headers = {
            "x-requests-remaining": "497",
            "x-requests-used": "3",
            "x-requests-last": "1",
        }

        response.json.side_effect = (
            requests.exceptions.JSONDecodeError(
                "Invalid JSON",
                "",
                0,
            )
        )

        mock_get.return_value = response

        with self.assertRaises(CollectorResponseError):
            self.collector.get_odds("soccer_epl")

        self.assertEqual(self.collector.requests_remaining, 497)
        self.assertEqual(self.collector.requests_used, 3)
        self.assertEqual(self.collector.last_request_cost, 1)
        self.assertIsNotNone(self.collector.quota_updated_at)
        self.assertFalse(self.collector.quota_is_stale)
        self.assertFalse(self.collector.quota_exhausted)

        mock_get.assert_called_once()
        response.json.assert_called_once()

    @patch("collectors.odds_collector.time.sleep")
    @patch("collectors.odds_collector.requests.get")
    def test_quota_restored_after_successful_retry(
        self,
        mock_get,
        mock_sleep,
    ) -> None:
        """QST-017: Restore fresh quota after a successful retry."""

        self.collector._update_quota({
            "x-requests-remaining": "498",
            "x-requests-used": "2",
            "x-requests-last": "1",
        })

        previous_timestamp = self.collector.quota_updated_at

        response = Mock()
        response.status_code = 200
        response.headers = {
            "x-requests-remaining": "498",
            "x-requests-used": "2",
            "x-requests-last": "0",
        }
        response.json.return_value = []

        mock_get.side_effect = [
            requests.exceptions.ConnectionError(
                "Simulated connection failure"
            ),
            response,
        ]

        def verify_intermediate_state(delay):
            self.assertTrue(self.collector.quota_is_stale)
            self.assertEqual(
                self.collector.requests_remaining,
                498,
            )
            self.assertEqual(
                self.collector.quota_updated_at,
                previous_timestamp,
            )

        mock_sleep.side_effect = verify_intermediate_state

        result = self.collector.get_sports()

        self.assertEqual(result, [])
        self.assertEqual(mock_get.call_count, 2)
        mock_sleep.assert_called_once()

        self.assertEqual(self.collector.requests_remaining, 498)
        self.assertEqual(self.collector.requests_used, 2)
        self.assertEqual(self.collector.last_request_cost, 0)
        self.assertFalse(self.collector.quota_is_stale)
        self.assertFalse(self.collector.quota_exhausted)

        self.assertGreaterEqual(
            self.collector.quota_updated_at,
            previous_timestamp,
        )

    def test_independent_quota_states(self) -> None:
        """QST-018: Keep quota state isolated between instances."""

        second_collector = OddsCollector()

        self.collector._update_quota({
            "x-requests-remaining": "0",
            "x-requests-used": "500",
            "x-requests-last": "1",
        })

        second_collector._update_quota({
            "x-requests-remaining": "400",
            "x-requests-used": "100",
            "x-requests-last": "0",
        })

        self.collector._mark_quota_stale()

        self.assertEqual(self.collector.requests_remaining, 0)
        self.assertTrue(self.collector.quota_exhausted)
        self.assertTrue(self.collector.quota_is_stale)

        self.assertEqual(second_collector.requests_remaining, 400)
        self.assertEqual(second_collector.requests_used, 100)
        self.assertEqual(second_collector.last_request_cost, 0)
        self.assertFalse(second_collector.quota_exhausted)
        self.assertFalse(second_collector.quota_is_stale)
        self.assertIsNotNone(second_collector.quota_updated_at)

    def test_free_endpoint_request_cost(self):
        """QST-019: Free endpoints have zero estimated cost."""

        cost = self.collector._estimate_request_cost(
            True,
            {},
        )

        self.assertEqual(cost, 0)

    def test_default_request_cost(self):
        """QST-020: Default regions and markets cost one credit."""

        with patch.object(
            OddsAPIConfig,
            "DEFAULT_REGIONS",
            "eu",
        ), patch.object(
            OddsAPIConfig,
            "DEFAULT_MARKETS",
            "h2h",
        ):
            cost = self.collector._estimate_request_cost(
                False,
                {},
            )

        self.assertEqual(cost, 1)

    def test_multiple_regions_request_cost(self):
        """QST-021: Request cost increases with region count."""

        params = {
            "regions": "eu,uk,us",
            "markets": "h2h",
        }

        cost = self.collector._estimate_request_cost(
            False,
            params,
        )

        self.assertEqual(cost, 3)

    def test_multiple_markets_request_cost(self):
        """QST-022: Request cost increases with market count."""

        params = {
            "regions": "eu",
            "markets": "h2h,totals,spreads",
        }

        cost = self.collector._estimate_request_cost(
            False,
            params,
        )

        self.assertEqual(cost, 3)

    def test_multiple_regions_and_markets_request_cost(self):
        """QST-023: Cost equals regions multiplied by markets."""

        params = {
            "regions": "eu,uk",
            "markets": "h2h,totals,spreads",
        }

        cost = self.collector._estimate_request_cost(
            False,
            params,
        )

        self.assertEqual(cost, 6)

    def test_partial_parameters_request_cost(self):
        """QST-024: Missing parameters use configured defaults."""

        test_cases = (
            ({"regions": "eu,uk"}, 2),
            ({"markets": "h2h,totals,spreads"}, 3),
        )

        with patch.object(
            OddsAPIConfig,
            "DEFAULT_REGIONS",
            "eu",
        ), patch.object(
            OddsAPIConfig,
            "DEFAULT_MARKETS",
            "h2h",
        ):
            for params, expected_cost in test_cases:
                with self.subTest(params=params):
                    cost = self.collector._estimate_request_cost(
                        False,
                        params,
                    )

                    self.assertEqual(cost, expected_cost)

    def test_request_cost_preserves_original_parameters(self):
        """QST-025: Cost estimation does not modify parameters."""

        params = {
            "regions": "eu,uk",
        }

        original_params = params.copy()

        self.collector._estimate_request_cost(
            False,
            params,
        )

        self.assertEqual(params, original_params)

    def test_free_endpoint_bypasses_exhausted_quota(self):
        """QST-026: Free requests are allowed despite exhaustion."""

        self.collector.requests_remaining = 0
        self.collector.quota_exhausted = True
        self.collector.quota_is_stale = False

        self.collector._check_quota(
            True,
            0,
        )

    def test_initial_unknown_quota_allows_request(self):
        """QST-027: Initial unknown quota permits a request."""

        self.assertIsNone(self.collector.requests_remaining)
        self.assertTrue(self.collector.quota_is_stale)
        self.assertFalse(self.collector.quota_exhausted)

        self.collector._check_quota(
            False,
            1,
        )

    def test_sufficient_fresh_quota_allows_request(self):
        """QST-028: Sufficient fresh quota permits a request."""

        self.collector.requests_remaining = 10
        self.collector.quota_is_stale = False

        self.collector._check_quota(
            False,
            2,
        )

    def test_quota_equal_to_cost_allows_request(self):
        """QST-029: Remaining quota equal to cost is sufficient."""

        self.collector.requests_remaining = 2
        self.collector.quota_is_stale = False

        self.collector._check_quota(
            False,
            2,
        )

    def test_insufficient_fresh_quota_blocks_request(self):
        """QST-030: Insufficient fresh quota blocks a request."""

        self.collector.requests_remaining = 1
        self.collector.quota_is_stale = False

        with self.assertRaises(QuotaExhaustedError):
            self.collector._check_quota(
                False,
                2,
            )

        self.assertEqual(
            self.collector.requests_remaining,
            1,
        )

        self.assertFalse(self.collector.quota_exhausted)
        self.assertFalse(self.collector.quota_is_stale)

    def test_insufficient_stale_quota_blocks_request(self):
        """QST-031: Stale insufficient quota blocks a request."""

        self.collector.requests_remaining = 1
        self.collector.quota_is_stale = True

        with self.assertRaises(QuotaExhaustedError):
            self.collector._check_quota(
                False,
                2,
            )

        self.assertTrue(self.collector.quota_is_stale)
        self.assertFalse(self.collector.quota_exhausted)

    def test_sufficient_stale_quota_allows_request(self):
        """QST-032: Stale sufficient quota permits a request."""

        self.collector.requests_remaining = 10
        self.collector.quota_is_stale = True

        self.collector._check_quota(
            False,
            2,
        )

        self.assertTrue(self.collector.quota_is_stale)

    def test_confirmed_exhaustion_blocks_billable_requests(self):
        """QST-033: Confirmed exhaustion overrides remaining quota."""

        self.collector.quota_exhausted = True

        for remaining in (None, 0, 10):
            for is_stale in (True, False):
                with self.subTest(
                    remaining=remaining,
                    is_stale=is_stale,
                ):
                    self.collector.requests_remaining = remaining
                    self.collector.quota_is_stale = is_stale

                    with self.assertRaises(QuotaExhaustedError):
                        self.collector._check_quota(
                            False,
                            1,
                        )

                    self.assertTrue(
                        self.collector.quota_exhausted
                    )

                    self.assertEqual(
                        self.collector.requests_remaining,
                        remaining,
                    )

                    self.assertEqual(
                        self.collector.quota_is_stale,
                        is_stale,
                    )

    def test_blocked_request_preserves_quota_state(self):
        """QST-034: Blocked requests perform no HTTP calls."""

        test_cases = (
            ("exhausted", 0, True, False),
            ("insufficient", 1, False, False),
            ("stale_insufficient", 1, False, True),
        )

        for name, remaining, exhausted, is_stale in test_cases:
            with self.subTest(scenario=name):

                self.collector.requests_remaining = remaining
                self.collector.requests_used = 500 - remaining
                self.collector.last_request_cost = 1
                self.collector.quota_exhausted = exhausted
                self.collector.quota_is_stale = is_stale
                self.collector.quota_updated_at = datetime.now(
                    timezone.utc
                )

                original_state = (
                    self.collector.requests_remaining,
                    self.collector.requests_used,
                    self.collector.last_request_cost,
                    self.collector.quota_exhausted,
                    self.collector.quota_is_stale,
                    self.collector.quota_updated_at,
                )

                with patch(
                    "collectors.odds_collector.requests.get"
                ) as mock_get, patch(
                    "collectors.odds_collector.time.sleep"
                ) as mock_sleep:

                    with self.assertRaises(QuotaExhaustedError):
                        self.collector._request(
                            "sports/soccer_epl/odds",
                            {
                                "regions": "eu,uk",
                                "markets": "h2h",
                            },
                        )

                mock_get.assert_not_called()
                mock_sleep.assert_not_called()

                current_state = (
                    self.collector.requests_remaining,
                    self.collector.requests_used,
                    self.collector.last_request_cost,
                    self.collector.quota_exhausted,
                    self.collector.quota_is_stale,
                    self.collector.quota_updated_at,
                )

                self.assertEqual(
                    current_state,
                    original_state,
                )

    def test_allowed_billable_request_executes_http_call(self):
        """QST-035: Sufficient quota permits HTTP execution."""

        self.collector._update_quota(
            {
                "x-requests-remaining": "2",
                "x-requests-used": "498",
                "x-requests-last": "1",
            }
        )

        response = Mock()
        response.status_code = 200
        response.headers = {
            "x-requests-remaining": "0",
            "x-requests-used": "500",
            "x-requests-last": "2",
        }
        response.json.return_value = [
            {"id": "test_event"}
        ]

        with patch(
            "collectors.odds_collector.requests.get",
            return_value=response,
        ) as mock_get:

            result = self.collector._request(
                "sports/soccer_epl/odds",
                {
                    "regions": "eu,uk",
                    "markets": "h2h",
                },
            )

        mock_get.assert_called_once()
        response.json.assert_called_once()

        self.assertEqual(
            result,
            [{"id": "test_event"}],
        )

        self.assertEqual(
            self.collector.requests_remaining,
            0,
        )

        self.assertEqual(
            self.collector.requests_used,
            500,
        )

        self.assertEqual(
            self.collector.last_request_cost,
            2,
        )

        self.assertTrue(self.collector.quota_exhausted)
        self.assertFalse(self.collector.quota_is_stale)

    def test_free_request_refreshes_exhausted_quota(self):
        """QST-036: Free requests can detect quota renewal."""

        self.collector._update_quota(
            {
                "x-requests-remaining": "0",
                "x-requests-used": "500",
                "x-requests-last": "1",
            }
        )

        self.assertTrue(self.collector.quota_exhausted)

        free_response = Mock()
        free_response.status_code = 200
        free_response.headers = {
            "x-requests-remaining": "500",
            "x-requests-used": "0",
            "x-requests-last": "0",
        }
        free_response.json.return_value = [
            {"key": "soccer_epl"}
        ]

        billable_response = Mock()
        billable_response.status_code = 200
        billable_response.headers = {
            "x-requests-remaining": "499",
            "x-requests-used": "1",
            "x-requests-last": "1",
        }
        billable_response.json.return_value = [
            {"id": "test_event"}
        ]

        with patch(
            "collectors.odds_collector.requests.get",
            side_effect=[
                free_response,
                billable_response,
            ],
        ) as mock_get:

            with self.assertRaises(QuotaExhaustedError):
                self.collector.get_odds("soccer_epl")

            mock_get.assert_not_called()

            sports = self.collector.get_sports()

            self.assertEqual(
                sports,
                [{"key": "soccer_epl"}],
            )

            self.assertEqual(
                self.collector.requests_remaining,
                500,
            )

            self.assertFalse(
                self.collector.quota_exhausted
            )

            self.assertFalse(
                self.collector.quota_is_stale
            )

            mock_get.assert_called_once()

            odds = self.collector.get_odds("soccer_epl")

            self.assertEqual(
                odds,
                [{"id": "test_event"}],
            )

        self.assertEqual(mock_get.call_count, 2)

        self.assertEqual(
            self.collector.requests_remaining,
            499,
        )

        self.assertEqual(
            self.collector.requests_used,
            1,
        )

        self.assertEqual(
            self.collector.last_request_cost,
            1,
        )

        self.assertFalse(self.collector.quota_exhausted)
        self.assertFalse(self.collector.quota_is_stale)

    def test_extract_quota_exhaustion_error_code(self):
        """QST-037: Recognize the quota exhaustion error code."""

        response = Mock()
        response.json.return_value = {
            "error_code": "OUT_OF_USAGE_CREDITS",
            "message": "Usage quota exhausted",
        }

        result = self.collector._extract_error_code(
            response
        )

        self.assertEqual(
            result,
            "OUT_OF_USAGE_CREDITS",
        )

        response.json.assert_called_once()

    def test_extract_frequency_limit_error_code(self):
        """QST-038: Recognize the frequency limit error code."""

        response = Mock()
        response.json.return_value = {
            "error_code": "EXCEEDED_FREQ_LIMIT",
            "message": "Too many requests",
        }

        result = self.collector._extract_error_code(
            response
        )

        self.assertEqual(
            result,
            "EXCEEDED_FREQ_LIMIT",
        )

        response.json.assert_called_once()

    def test_extract_unknown_error_codes(self):
        """QST-039: Reject unrecognized string error codes."""

        error_codes = (
            "INVALID_KEY",
            "MISSING_KEY",
            "UNKNOWN_ERROR",
            "",
            " ",
            "exceeded_freq_limit",
            " EXCEEDED_FREQ_LIMIT ",
            "OUT_OF_USAGE_CREDITS_EXTRA",
        )

        for error_code in error_codes:
            with self.subTest(error_code=error_code):

                response = Mock()
                response.json.return_value = {
                    "error_code": error_code,
                }

                result = self.collector._extract_error_code(
                    response
                )

                self.assertIsNone(result)
                response.json.assert_called_once()

    def test_extract_missing_error_code(self):
        """QST-040: Missing error codes return None."""

        payloads = (
            {},
            {"message": "Too many requests"},
            {"code": "EXCEEDED_FREQ_LIMIT"},
            {"errorCode": "OUT_OF_USAGE_CREDITS"},
        )

        for payload in payloads:
            with self.subTest(payload=payload):

                response = Mock()
                response.json.return_value = payload

                result = self.collector._extract_error_code(
                    response
                )

                self.assertIsNone(result)
                response.json.assert_called_once()

    def test_extract_invalid_error_code_types(self):
        """QST-041: Reject non-string error codes."""

        error_codes = (
            None,
            True,
            False,
            429,
            1.5,
            [],
            ["EXCEEDED_FREQ_LIMIT"],
            {},
            {"code": "OUT_OF_USAGE_CREDITS"},
        )

        for error_code in error_codes:
            with self.subTest(error_code=error_code):

                response = Mock()
                response.json.return_value = {
                    "error_code": error_code,
                }

                result = self.collector._extract_error_code(
                    response
                )

                self.assertIsNone(result)
                response.json.assert_called_once()

    def test_extract_error_code_from_non_dictionary_json(self):
        """QST-042: Reject unexpected JSON structures."""

        payloads = (
            None,
            [],
            [{"error_code": "EXCEEDED_FREQ_LIMIT"}],
            "OUT_OF_USAGE_CREDITS",
            429,
            1.5,
            True,
            False,
        )

        for payload in payloads:
            with self.subTest(payload=payload):

                response = Mock()
                response.json.return_value = payload

                result = self.collector._extract_error_code(
                    response
                )

                self.assertIsNone(result)
                response.json.assert_called_once()

    def test_extract_error_code_from_invalid_json(self):
        """QST-043: Invalid JSON returns None safely."""

        response = Mock()
        response.json.side_effect = (
            requests.exceptions.JSONDecodeError(
                "Expecting value",
                "<html>Error</html>",
                0,
            )
        )

        result = self.collector._extract_error_code(
            response
        )

        self.assertIsNone(result)
        response.json.assert_called_once()

    def test_classify_http_401_quota_exhaustion(self):
        """QST-044: HTTP 401 can indicate quota exhaustion."""

        error = self.collector._classify_http_error(
            status_code=401,
            error_code="OUT_OF_USAGE_CREDITS",
            safe_endpoint="sports/odds",
            retry_after=None,
            attempt=1,
        )

        self.assertIs(
            type(error),
            QuotaExhaustedError,
        )

        self.assertEqual(error.status_code, 401)
        self.assertEqual(error.attempt, 1)
        self.assertEqual(error.endpoint, "sports/odds")
        self.assertIsNone(error.retry_after)

        self.assertTrue(self.collector.quota_exhausted)
        self.assertTrue(self.collector.quota_is_stale)
        self.assertIsNone(self.collector.requests_remaining)

    def test_classify_http_429_quota_exhaustion(self):
        """QST-045: Quota exhaustion takes precedence over HTTP 429."""

        error = self.collector._classify_http_error(
            status_code=429,
            error_code="OUT_OF_USAGE_CREDITS",
            safe_endpoint="sports/odds",
            retry_after=60.0,
            attempt=2,
        )

        self.assertIs(
            type(error),
            QuotaExhaustedError,
        )

        self.assertEqual(error.status_code, 429)
        self.assertEqual(error.attempt, 2)
        self.assertEqual(error.retry_after, 60.0)

        self.assertTrue(self.collector.quota_exhausted)
        self.assertTrue(self.collector.quota_is_stale)

    def test_classify_exhaustion_with_conflicting_quota(self):
        """QST-046: Exhaustion overrides conflicting quota headers."""

        self.collector._update_quota(
            {
                "x-requests-remaining": "10",
                "x-requests-used": "490",
                "x-requests-last": "1",
            }
        )

        original_timestamp = self.collector.quota_updated_at

        self.assertFalse(self.collector.quota_exhausted)
        self.assertFalse(self.collector.quota_is_stale)

        error = self.collector._classify_http_error(
            status_code=401,
            error_code="OUT_OF_USAGE_CREDITS",
            safe_endpoint="sports/odds",
            retry_after=None,
            attempt=1,
        )

        self.assertIs(
            type(error),
            QuotaExhaustedError,
        )

        self.assertTrue(self.collector.quota_exhausted)
        self.assertTrue(self.collector.quota_is_stale)

        self.assertEqual(self.collector.requests_remaining, 10)
        self.assertEqual(self.collector.requests_used, 490)
        self.assertEqual(self.collector.last_request_cost, 1)

        self.assertEqual(
            self.collector.quota_updated_at,
            original_timestamp,
        )

    def test_classify_exhaustion_preserves_zero_quota_freshness(self):
        """QST-047: Consistent exhaustion preserves quota freshness."""

        for is_stale in (False, True):
            with self.subTest(is_stale=is_stale):

                self.collector._update_quota(
                    {
                        "x-requests-remaining": "0",
                        "x-requests-used": "500",
                        "x-requests-last": "1",
                    }
                )

                self.collector.quota_is_stale = is_stale

                original_timestamp = (
                    self.collector.quota_updated_at
                )

                error = self.collector._classify_http_error(
                    status_code=401,
                    error_code="OUT_OF_USAGE_CREDITS",
                    safe_endpoint="sports/odds",
                    retry_after=None,
                    attempt=1,
                )

                self.assertIs(
                    type(error),
                    QuotaExhaustedError,
                )

                self.assertTrue(
                    self.collector.quota_exhausted
                )

                self.assertEqual(
                    self.collector.requests_remaining,
                    0,
                )

                self.assertEqual(
                    self.collector.quota_is_stale,
                    is_stale,
                )

                self.assertEqual(
                    self.collector.quota_updated_at,
                    original_timestamp,
                )

    def test_classify_confirmed_frequency_limit(self):
        """QST-048: Confirmed frequency limit returns RateLimitError."""

        self.collector._update_quota(
            {
                "x-requests-remaining": "100",
                "x-requests-used": "400",
                "x-requests-last": "0",
            }
        )

        error = self.collector._classify_http_error(
            status_code=429,
            error_code="EXCEEDED_FREQ_LIMIT",
            safe_endpoint="sports/odds",
            retry_after=5.0,
            attempt=1,
        )

        self.assertIs(
            type(error),
            RateLimitError,
        )

        self.assertEqual(error.status_code, 429)
        self.assertEqual(error.retry_after, 5.0)
        self.assertEqual(error.attempt, 1)
        self.assertEqual(error.endpoint, "sports/odds")

        self.assertEqual(self.collector.requests_remaining, 100)
        self.assertFalse(self.collector.quota_exhausted)
        self.assertFalse(self.collector.quota_is_stale)

    def test_classify_unconfirmed_rate_limit(self):
        """QST-049: Unclassified HTTP 429 returns RateLimitError."""

        for error_code in (None, "UNKNOWN_ERROR"):
            with self.subTest(error_code=error_code):

                error = self.collector._classify_http_error(
                    status_code=429,
                    error_code=error_code,
                    safe_endpoint="sports",
                    retry_after=None,
                    attempt=1,
                )

                self.assertIs(
                    type(error),
                    RateLimitError,
                )

                self.assertEqual(error.status_code, 429)
                self.assertEqual(error.endpoint, "sports")
                self.assertIsNone(error.retry_after)

                self.assertFalse(
                    self.collector.quota_exhausted
                )

                self.assertTrue(
                    self.collector.quota_is_stale
                )

    def test_classify_other_http_errors(self):
        """QST-050: Other errors retain generic HTTP classification."""

        test_cases = (
            (302, None),
            (400, None),
            (401, None),
            (403, None),
            (404, None),
            (500, None),
            (503, None),
            (403, "EXCEEDED_FREQ_LIMIT"),
            (503, "EXCEEDED_FREQ_LIMIT"),
        )

        for status_code, error_code in test_cases:
            with self.subTest(
                status_code=status_code,
                error_code=error_code,
            ):

                error = self.collector._classify_http_error(
                    status_code=status_code,
                    error_code=error_code,
                    safe_endpoint="sports",
                    retry_after=None,
                    attempt=1,
                )

                self.assertIs(
                    type(error),
                    CollectorHTTPError,
                )

                self.assertEqual(
                    error.status_code,
                    status_code,
                )

                self.assertEqual(error.endpoint, "sports")
                self.assertEqual(error.attempt, 1)

                self.assertFalse(
                    self.collector.quota_exhausted
                )

    def test_retry_denied_for_non_429_status(self):
        """QST-051: Only HTTP 429 permits rate limit retry."""

        self.collector._update_quota(
            {"x-requests-remaining": "100"}
        )

        for status_code in (400, 401, 403, 404, 500, 503):
            for is_free_endpoint in (True, False):
                with self.subTest(
                    status_code=status_code,
                    is_free_endpoint=is_free_endpoint,
                ):

                    result = self.collector._can_retry_rate_limit(
                        status_code=status_code,
                        error_code="EXCEEDED_FREQ_LIMIT",
                        is_free_endpoint=is_free_endpoint,
                        estimated_cost=0 if is_free_endpoint else 1,
                    )

                    self.assertFalse(result)

    def test_retry_denied_for_unconfirmed_rate_limit(self):
        """QST-052: Unconfirmed HTTP 429 never permits retry."""

        self.collector._update_quota(
            {"x-requests-remaining": "100"}
        )

        for error_code in (None, "UNKNOWN_ERROR", ""):
            for is_free_endpoint in (True, False):
                with self.subTest(
                    error_code=error_code,
                    is_free_endpoint=is_free_endpoint,
                ):

                    result = self.collector._can_retry_rate_limit(
                        status_code=429,
                        error_code=error_code,
                        is_free_endpoint=is_free_endpoint,
                        estimated_cost=0 if is_free_endpoint else 1,
                    )

                    self.assertFalse(result)

    def test_retry_denied_for_quota_exhaustion_code(self):
        """QST-053: Quota exhaustion never permits rate limit retry."""

        self.collector._update_quota(
            {"x-requests-remaining": "100"}
        )

        for is_free_endpoint in (True, False):
            with self.subTest(
                is_free_endpoint=is_free_endpoint,
            ):

                result = self.collector._can_retry_rate_limit(
                    status_code=429,
                    error_code="OUT_OF_USAGE_CREDITS",
                    is_free_endpoint=is_free_endpoint,
                    estimated_cost=0 if is_free_endpoint else 1,
                )

                self.assertFalse(result)

    def test_free_endpoint_frequency_limit_retry(self):
        """QST-054: Free endpoints permit confirmed frequency retry."""

        quota_states = (
            (None, True, False),
            (0, False, True),
            (0, True, True),
            (100, False, False),
            (100, True, False),
            (100, True, True),
        )

        for remaining, is_stale, exhausted in quota_states:
            with self.subTest(
                remaining=remaining,
                is_stale=is_stale,
                exhausted=exhausted,
            ):

                self.collector.requests_remaining = remaining
                self.collector.quota_is_stale = is_stale
                self.collector.quota_exhausted = exhausted

                result = self.collector._can_retry_rate_limit(
                    status_code=429,
                    error_code="EXCEEDED_FREQ_LIMIT",
                    is_free_endpoint=True,
                    estimated_cost=0,
                )

                self.assertTrue(result)

    def test_billable_retry_denied_for_exhausted_quota(self):
        """QST-055: Confirmed exhaustion blocks billable retry."""

        for remaining in (None, 0, 100):
            for is_stale in (False, True):
                with self.subTest(
                    remaining=remaining,
                    is_stale=is_stale,
                ):

                    self.collector.requests_remaining = remaining
                    self.collector.quota_is_stale = is_stale
                    self.collector.quota_exhausted = True

                    result = self.collector._can_retry_rate_limit(
                        status_code=429,
                        error_code="EXCEEDED_FREQ_LIMIT",
                        is_free_endpoint=False,
                        estimated_cost=1,
                    )

                    self.assertFalse(result)

    def test_billable_retry_denied_for_stale_quota(self):
        """QST-056: Stale quota cannot authorize billable retry."""

        self.collector._update_quota(
            {"x-requests-remaining": "100"}
        )

        self.collector._mark_quota_stale()

        result = self.collector._can_retry_rate_limit(
            status_code=429,
            error_code="EXCEEDED_FREQ_LIMIT",
            is_free_endpoint=False,
            estimated_cost=1,
        )

        self.assertFalse(result)
        self.assertEqual(self.collector.requests_remaining, 100)
        self.assertTrue(self.collector.quota_is_stale)
        self.assertFalse(self.collector.quota_exhausted)

    def test_billable_retry_denied_for_unknown_quota(self):
        """QST-057: Unknown remaining quota blocks billable retry."""

        self.collector.requests_remaining = None
        self.collector.quota_is_stale = False
        self.collector.quota_exhausted = False

        result = self.collector._can_retry_rate_limit(
            status_code=429,
            error_code="EXCEEDED_FREQ_LIMIT",
            is_free_endpoint=False,
            estimated_cost=1,
        )

        self.assertFalse(result)

    def test_billable_retry_denied_for_insufficient_quota(self):
        """QST-058: Remaining quota must cover estimated retry cost."""

        self.collector._update_quota(
            {"x-requests-remaining": "1"}
        )

        result = self.collector._can_retry_rate_limit(
            status_code=429,
            error_code="EXCEEDED_FREQ_LIMIT",
            is_free_endpoint=False,
            estimated_cost=2,
        )

        self.assertFalse(result)
        self.assertEqual(self.collector.requests_remaining, 1)
        self.assertFalse(self.collector.quota_is_stale)
        self.assertFalse(self.collector.quota_exhausted)

    def test_billable_retry_allowed_for_exact_quota(self):
        """QST-059: Exact remaining quota permits billable retry."""

        self.collector._update_quota(
            {"x-requests-remaining": "2"}
        )

        result = self.collector._can_retry_rate_limit(
            status_code=429,
            error_code="EXCEEDED_FREQ_LIMIT",
            is_free_endpoint=False,
            estimated_cost=2,
        )

        self.assertTrue(result)
        self.assertEqual(self.collector.requests_remaining, 2)
        self.assertFalse(self.collector.quota_is_stale)
        self.assertFalse(self.collector.quota_exhausted)

    def test_billable_retry_allowed_for_sufficient_quota(self):
        """QST-060: Sufficient fresh quota permits billable retry."""

        self.collector._update_quota(
            {
                "x-requests-remaining": "100",
                "x-requests-used": "400",
                "x-requests-last": "1",
            }
        )

        original_timestamp = self.collector.quota_updated_at

        result = self.collector._can_retry_rate_limit(
            status_code=429,
            error_code="EXCEEDED_FREQ_LIMIT",
            is_free_endpoint=False,
            estimated_cost=2,
        )

        self.assertTrue(result)

        self.assertEqual(self.collector.requests_remaining, 100)
        self.assertEqual(self.collector.requests_used, 400)
        self.assertEqual(self.collector.last_request_cost, 1)

        self.assertFalse(self.collector.quota_is_stale)
        self.assertFalse(self.collector.quota_exhausted)

        self.assertEqual(
            self.collector.quota_updated_at,
            original_timestamp,
        )

    @staticmethod
    def _make_http_response(
        status_code=200,
        headers=None,
        payload=None,
    ):
        """Create a mocked HTTP response for integration tests."""

        response = Mock()
        response.status_code = status_code
        response.headers = (
            {} if headers is None else headers
        )
        response.json.return_value = (
            [] if payload is None else payload
        )

        return response

    @patch("collectors.odds_collector.time.sleep")
    @patch("collectors.odds_collector.requests.get")
    def test_free_frequency_limit_retry_success(
        self, mock_get, mock_sleep
    ):
        """QST-061: Confirmed frequency limit permits free retry."""

        failed_response = self._make_http_response(
            status_code=429,
            headers={"Retry-After": "5"},
            payload={
                "error_code": "EXCEEDED_FREQ_LIMIT",
            },
        )

        expected_result = [
            {"key": "soccer_epl"}
        ]

        successful_response = self._make_http_response(
            headers={"x-requests-remaining": "100"},
            payload=expected_result,
        )

        mock_get.side_effect = [
            failed_response,
            successful_response,
        ]

        result = self.collector.get_sports()

        self.assertEqual(result, expected_result)
        self.assertEqual(mock_get.call_count, 2)

        mock_sleep.assert_called_once_with(5.0)

        failed_response.json.assert_called_once()
        successful_response.json.assert_called_once()

        self.assertEqual(self.collector.requests_remaining, 100)
        self.assertFalse(self.collector.quota_is_stale)
        self.assertFalse(self.collector.quota_exhausted)

    @patch("collectors.odds_collector.time.sleep")
    @patch("collectors.odds_collector.requests.get")
    def test_free_frequency_retry_with_exhausted_quota(
        self, mock_get, mock_sleep
    ):
        """QST-062: Exhausted quota does not block free retry."""

        self.collector._update_quota(
            {"x-requests-remaining": "0"}
        )

        mock_get.side_effect = [
            self._make_http_response(
                status_code=429,
                headers={"Retry-After": "3"},
                payload={
                    "error_code": "EXCEEDED_FREQ_LIMIT",
                },
            ),
            self._make_http_response(
                headers={"x-requests-remaining": "0"},
            ),
        ]

        result = self.collector.get_sports()

        self.assertEqual(result, [])
        self.assertEqual(mock_get.call_count, 2)

        mock_sleep.assert_called_once_with(3.0)

        self.assertEqual(self.collector.requests_remaining, 0)
        self.assertTrue(self.collector.quota_exhausted)
        self.assertFalse(self.collector.quota_is_stale)

    @patch("collectors.odds_collector.time.sleep")
    @patch("collectors.odds_collector.requests.get")
    def test_billable_frequency_retry_with_sufficient_quota(
        self, mock_get, mock_sleep
    ):
        """QST-063: Fresh sufficient quota permits billable retry."""

        failed_response = self._make_http_response(
            status_code=429,
            headers={
                "Retry-After": "5",
                "x-requests-remaining": "100",
                "x-requests-used": "400",
                "x-requests-last": "0",
            },
            payload={
                "error_code": "EXCEEDED_FREQ_LIMIT",
            },
        )

        successful_response = self._make_http_response(
            headers={
                "x-requests-remaining": "99",
                "x-requests-used": "401",
                "x-requests-last": "1",
            },
            payload=[{"id": "test_event"}],
        )

        mock_get.side_effect = [
            failed_response,
            successful_response,
        ]

        result = self.collector.get_odds("soccer_epl")

        self.assertEqual(
            result,
            [{"id": "test_event"}],
        )

        self.assertEqual(mock_get.call_count, 2)
        mock_sleep.assert_called_once_with(5.0)

        self.assertEqual(
            mock_get.call_args_list[0],
            mock_get.call_args_list[1],
        )

        failed_response.json.assert_called_once()
        successful_response.json.assert_called_once()

        self.assertEqual(self.collector.requests_remaining, 99)
        self.assertEqual(self.collector.requests_used, 401)
        self.assertEqual(self.collector.last_request_cost, 1)

        self.assertFalse(self.collector.quota_is_stale)
        self.assertFalse(self.collector.quota_exhausted)

    @patch("collectors.odds_collector.time.sleep")
    @patch("collectors.odds_collector.requests.get")
    def test_billable_frequency_retry_with_exact_quota(
        self, mock_get, mock_sleep
    ):
        """QST-064: Exact required quota permits billable retry."""

        mock_get.side_effect = [
            self._make_http_response(
                status_code=429,
                headers={
                    "Retry-After": "2",
                    "x-requests-remaining": "1",
                },
                payload={
                    "error_code": "EXCEEDED_FREQ_LIMIT",
                },
            ),
            self._make_http_response(
                headers={
                    "x-requests-remaining": "0",
                    "x-requests-last": "1",
                },
            ),
        ]

        result = self.collector.get_odds("soccer_epl")

        self.assertEqual(result, [])
        self.assertEqual(mock_get.call_count, 2)

        mock_sleep.assert_called_once_with(2.0)

        self.assertEqual(self.collector.requests_remaining, 0)
        self.assertEqual(self.collector.last_request_cost, 1)

        self.assertTrue(self.collector.quota_exhausted)
        self.assertFalse(self.collector.quota_is_stale)

    @patch("collectors.odds_collector.time.sleep")
    @patch("collectors.odds_collector.requests.get")
    def test_billable_frequency_retry_denied_insufficient_quota(
        self, mock_get, mock_sleep
    ):
        """QST-065: Insufficient quota blocks billable retry."""

        mock_get.return_value = self._make_http_response(
            status_code=429,
            headers={
                "Retry-After": "5",
                "x-requests-remaining": "1",
            },
            payload={
                "error_code": "EXCEEDED_FREQ_LIMIT",
            },
        )

        with self.assertRaises(RateLimitError) as context:

            self.collector._request(
                "sports/soccer_epl/odds",
                params={
                    "regions": "eu,uk",
                    "markets": "h2h",
                },
            )

        self.assertEqual(context.exception.attempt, 1)

        mock_get.assert_called_once()
        mock_sleep.assert_not_called()

        self.assertEqual(self.collector.requests_remaining, 1)
        self.assertFalse(self.collector.quota_is_stale)
        self.assertFalse(self.collector.quota_exhausted)

    @patch("collectors.odds_collector.time.sleep")
    @patch("collectors.odds_collector.requests.get")
    def test_billable_frequency_retry_denied_missing_quota(
        self, mock_get, mock_sleep
    ):
        """QST-066: Missing quota headers block billable retry."""

        self.collector._update_quota(
            {"x-requests-remaining": "100"}
        )

        original_timestamp = self.collector.quota_updated_at

        mock_get.return_value = self._make_http_response(
            status_code=429,
            headers={"Retry-After": "5"},
            payload={
                "error_code": "EXCEEDED_FREQ_LIMIT",
            },
        )

        with self.assertRaises(RateLimitError):

            self.collector.get_odds("soccer_epl")

        mock_get.assert_called_once()
        mock_sleep.assert_not_called()

        self.assertEqual(self.collector.requests_remaining, 100)
        self.assertTrue(self.collector.quota_is_stale)
        self.assertFalse(self.collector.quota_exhausted)

        self.assertEqual(
            self.collector.quota_updated_at,
            original_timestamp,
        )

    @patch("collectors.odds_collector.time.sleep")
    @patch("collectors.odds_collector.requests.get")
    def test_billable_frequency_retry_denied_invalid_quota(
        self, mock_get, mock_sleep
    ):
        """QST-067: Invalid quota headers block billable retry."""

        self.collector._update_quota(
            {"x-requests-remaining": "100"}
        )

        original_timestamp = self.collector.quota_updated_at

        mock_get.return_value = self._make_http_response(
            status_code=429,
            headers={
                "Retry-After": "5",
                "x-requests-remaining": "invalid",
            },
            payload={
                "error_code": "EXCEEDED_FREQ_LIMIT",
            },
        )

        with self.assertRaises(RateLimitError):

            self.collector.get_odds("soccer_epl")

        mock_get.assert_called_once()
        mock_sleep.assert_not_called()

        self.assertEqual(self.collector.requests_remaining, 100)
        self.assertTrue(self.collector.quota_is_stale)
        self.assertFalse(self.collector.quota_exhausted)

        self.assertEqual(
            self.collector.quota_updated_at,
            original_timestamp,
        )

    @patch("collectors.odds_collector.time.sleep")
    @patch("collectors.odds_collector.requests.get")
    def test_provider_quota_exhaustion_without_retry(
        self, mock_get, mock_sleep
    ):
        """QST-068: Provider exhaustion blocks subsequent paid requests."""

        for status_code in (401, 429):
            with self.subTest(status_code=status_code):

                self.collector._update_quota(
                    {"x-requests-remaining": "100"}
                )

                mock_get.reset_mock()
                mock_sleep.reset_mock()

                response = self._make_http_response(
                    status_code=status_code,
                    headers={
                        "Retry-After": "5",
                        "x-requests-remaining": "100",
                    },
                    payload={
                        "error_code": "OUT_OF_USAGE_CREDITS",
                    },
                )

                mock_get.return_value = response

                with self.assertRaises(
                    QuotaExhaustedError
                ) as context:

                    self.collector.get_odds("soccer_epl")

                self.assertEqual(
                    context.exception.status_code,
                    status_code,
                )

                self.assertEqual(
                    context.exception.attempt,
                    1,
                )

                self.assertTrue(
                    self.collector.quota_exhausted
                )

                self.assertTrue(
                    self.collector.quota_is_stale
                )

                self.assertEqual(
                    self.collector.requests_remaining,
                    100,
                )

                with self.assertRaises(QuotaExhaustedError):

                    self.collector.get_odds("soccer_epl")

                mock_get.assert_called_once()
                mock_sleep.assert_not_called()
                response.json.assert_called_once()

    @patch("collectors.odds_collector.time.sleep")
    @patch("collectors.odds_collector.requests.get")
    def test_unclassified_rate_limit_without_retry(
        self, mock_get, mock_sleep
    ):
        """QST-069: Unknown HTTP 429 does not permit retry."""

        payloads = (
            {},
            {"error_code": "UNKNOWN_ERROR"},
            {"message": "Too many requests"},
        )

        for payload in payloads:
            for is_free_endpoint in (True, False):
                with self.subTest(
                    payload=payload,
                    is_free_endpoint=is_free_endpoint,
                ):

                    self.collector._update_quota(
                        {"x-requests-remaining": "100"}
                    )

                    mock_get.reset_mock()
                    mock_sleep.reset_mock()

                    response = self._make_http_response(
                        status_code=429,
                        headers={
                            "Retry-After": "5",
                            "x-requests-remaining": "100",
                        },
                        payload=payload,
                    )

                    mock_get.return_value = response

                    with self.assertRaises(RateLimitError):

                        if is_free_endpoint:
                            self.collector.get_sports()
                        else:
                            self.collector.get_odds(
                                "soccer_epl"
                            )

                    mock_get.assert_called_once()
                    mock_sleep.assert_not_called()
                    response.json.assert_called_once()

                    self.assertFalse(
                        self.collector.quota_exhausted
                    )

                    self.assertFalse(
                        self.collector.quota_is_stale
                    )

    @patch("collectors.odds_collector.time.sleep")
    @patch("collectors.odds_collector.requests.get")
    def test_frequency_retry_denied_excessive_retry_after(
        self, mock_get, mock_sleep
    ):
        """QST-070: Excessive Retry-After prevents automatic retry."""

        retry_after = int(HttpConfig.MAX_RETRY_DELAY) + 1

        for is_free_endpoint in (True, False):
            with self.subTest(
                is_free_endpoint=is_free_endpoint,
            ):

                self.collector._update_quota(
                    {"x-requests-remaining": "100"}
                )

                mock_get.reset_mock()
                mock_sleep.reset_mock()

                mock_get.return_value = self._make_http_response(
                    status_code=429,
                    headers={
                        "Retry-After": str(retry_after),
                        "x-requests-remaining": "100",
                    },
                    payload={
                        "error_code": "EXCEEDED_FREQ_LIMIT",
                    },
                )

                with self.assertRaises(RateLimitError) as context:

                    if is_free_endpoint:
                        self.collector.get_sports()
                    else:
                        self.collector.get_odds("soccer_epl")

                self.assertEqual(
                    context.exception.retry_after,
                    float(retry_after),
                )

                self.assertEqual(
                    context.exception.attempt,
                    1,
                )

                mock_get.assert_called_once()
                mock_sleep.assert_not_called()

    @patch("collectors.odds_collector.time.sleep")
    @patch("collectors.odds_collector.requests.get")
    def test_frequency_retry_stops_at_maximum_attempts(
        self, mock_get, mock_sleep
    ):
        """QST-071: Frequency retry respects maximum attempts."""

        for is_free_endpoint in (True, False):
            with self.subTest(
                is_free_endpoint=is_free_endpoint,
            ):

                self.collector._update_quota(
                    {"x-requests-remaining": "100"}
                )

                mock_get.reset_mock()
                mock_sleep.reset_mock()

                response = self._make_http_response(
                    status_code=429,
                    headers={
                        "Retry-After": "2",
                        "x-requests-remaining": "100",
                    },
                    payload={
                        "error_code": "EXCEEDED_FREQ_LIMIT",
                    },
                )

                mock_get.return_value = response

                with self.assertRaises(RateLimitError) as context:

                    if is_free_endpoint:
                        self.collector.get_sports()
                    else:
                        self.collector.get_odds("soccer_epl")

                self.assertEqual(
                    context.exception.attempt,
                    HttpConfig.MAX_ATTEMPTS,
                )

                self.assertEqual(
                    mock_get.call_count,
                    HttpConfig.MAX_ATTEMPTS,
                )

                self.assertEqual(
                    mock_sleep.call_count,
                    HttpConfig.MAX_ATTEMPTS - 1,
                )

                self.assertEqual(
                    response.json.call_count,
                    HttpConfig.MAX_ATTEMPTS,
                )

                for sleep_call in mock_sleep.call_args_list:
                    self.assertEqual(
                        sleep_call.args,
                        (2.0,),
                    )

    @patch("collectors.odds_collector.time.sleep")
    @patch("collectors.odds_collector.requests.get")
    def test_quota_rechecked_before_billable_retry(
        self, mock_get, mock_sleep
    ):
        """QST-072: Every billable attempt rechecks available quota."""

        response = self._make_http_response(
            status_code=429,
            headers={
                "Retry-After": "5",
                "x-requests-remaining": "100",
            },
            payload={
                "error_code": "EXCEEDED_FREQ_LIMIT",
            },
        )

        mock_get.return_value = response

        def simulate_quota_change(delay):

            self.assertEqual(delay, 5.0)

            self.assertEqual(
                self.collector.requests_remaining,
                100,
            )

            self.assertFalse(
                self.collector.quota_is_stale
            )

            self.collector._update_quota(
                {"x-requests-remaining": "1"}
            )

        mock_sleep.side_effect = simulate_quota_change

        with self.assertRaises(QuotaExhaustedError):

            self.collector._request(
                "sports/soccer_epl/odds",
                params={
                    "regions": "eu,uk",
                    "markets": "h2h",
                },
            )

        mock_get.assert_called_once()
        mock_sleep.assert_called_once_with(5.0)
        response.json.assert_called_once()

        self.assertEqual(self.collector.requests_remaining, 1)
        self.assertFalse(self.collector.quota_is_stale)
        self.assertFalse(self.collector.quota_exhausted)

    @patch("collectors.odds_collector.time.sleep")
    @patch("collectors.odds_collector.requests.get")
    def test_malformed_rate_limit_response_without_retry(
        self, mock_get, mock_sleep
    ):
        """QST-073: Malformed error responses never authorize retry."""

        payloads = (
            [],
            "Too many requests",
            {"error_code": None},
            {"error_code": 429},
            {"error_code": ["EXCEEDED_FREQ_LIMIT"]},
            {"error_code": {"code": "EXCEEDED_FREQ_LIMIT"}},
            "<html>Error</html>",
        )

        for payload in payloads:
            for is_free_endpoint in (True, False):
                with self.subTest(
                    payload=payload,
                    is_free_endpoint=is_free_endpoint,
                ):

                    self.collector._update_quota(
                        {"x-requests-remaining": "100"}
                    )

                    mock_get.reset_mock()
                    mock_sleep.reset_mock()

                    response = self._make_http_response(
                        status_code=429,
                        headers={
                            "Retry-After": "5",
                            "x-requests-remaining": "100",
                        },
                        payload=payload,
                    )

                    if payload == "<html>Error</html>":
                        response.json.side_effect = (
                            requests.exceptions.JSONDecodeError(
                                "Expecting value",
                                payload,
                                0,
                            )
                        )

                    mock_get.return_value = response

                    with self.assertRaises(RateLimitError) as context:

                        if is_free_endpoint:
                            self.collector.get_sports()
                        else:
                            self.collector.get_odds("soccer_epl")

                    self.assertIs(
                        type(context.exception),
                        RateLimitError,
                    )

                    self.assertEqual(
                        context.exception.status_code,
                        429,
                    )

                    self.assertEqual(
                        context.exception.attempt,
                        1,
                    )

                    mock_get.assert_called_once()
                    mock_sleep.assert_not_called()
                    response.json.assert_called_once()

                    self.assertEqual(
                        self.collector.requests_remaining,
                        100,
                    )

                    self.assertFalse(
                        self.collector.quota_is_stale
                    )

                    self.assertFalse(
                        self.collector.quota_exhausted
                    )

    @patch("builtins.print")
    @patch("collectors.odds_collector.time.sleep")
    @patch("collectors.odds_collector.requests.get")
    def test_sensitive_provider_error_response_not_exposed(
        self, mock_get, mock_sleep, mock_print
    ):
        """QST-074: Provider error bodies do not leak sensitive data."""

        sensitive_marker = "PRIVATE_PROVIDER_ERROR_DETAILS"

        sensitive_url = (
            "https://api.the-odds-api.com/v4/sports"
            f"?apiKey={self.collector.api_key}"
        )

        test_cases = (
            (
                401,
                "OUT_OF_USAGE_CREDITS",
                QuotaExhaustedError,
            ),
            (
                429,
                "UNKNOWN_ERROR",
                RateLimitError,
            ),
            (
                403,
                "INVALID_KEY",
                CollectorHTTPError,
            ),
        )

        for status_code, error_code, expected_error in test_cases:
            with self.subTest(
                status_code=status_code,
                error_code=error_code,
            ):

                self.collector._update_quota(
                    {"x-requests-remaining": "100"}
                )

                mock_get.reset_mock()
                mock_sleep.reset_mock()
                mock_print.reset_mock()

                response = self._make_http_response(
                    status_code=status_code,
                    headers={
                        "x-requests-remaining": "100",
                    },
                    payload={
                        "error_code": error_code,
                        "message": sensitive_marker,
                        "api_key": self.collector.api_key,
                        "url": sensitive_url,
                    },
                )

                mock_get.return_value = response

                with self.assertRaises(expected_error) as context:

                    self.collector.get_odds("soccer_epl")

                error = context.exception

                self.assertIs(
                    type(error),
                    expected_error,
                )

                for sensitive_value in (
                    self.collector.api_key,
                    sensitive_marker,
                    sensitive_url,
                ):
                    self.assertNotIn(
                        sensitive_value,
                        str(error),
                    )

                    self.assertNotIn(
                        sensitive_value,
                        repr(error),
                    )

                mock_get.assert_called_once()
                mock_sleep.assert_not_called()
                mock_print.assert_not_called()
                response.json.assert_called_once()

    def test_parse_quota_header_exceeding_integer_digit_limit(self):
        """QST-075: Oversized integer headers are rejected safely."""

        original_limit = sys.get_int_max_str_digits()

        self.addCleanup(
            sys.set_int_max_str_digits,
            original_limit,
        )

        digit_limit = 4300

        sys.set_int_max_str_digits(digit_limit)

        oversized_header = "9" * (digit_limit + 1)

        result = self.collector._parse_quota_header(
            oversized_header
        )

        self.assertIsNone(result)