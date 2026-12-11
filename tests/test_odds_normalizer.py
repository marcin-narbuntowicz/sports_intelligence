import unittest
from copy import deepcopy

import pandas as pd
from pandas.testing import assert_frame_equal

from processing.odds_normalizer import normalize_odds


class TestOddsNormalizer(unittest.TestCase):

    def setUp(self):
        self.raw_odds = [
            {
                "id": "TEST_EVENT_001",
                "sport_key": "soccer_epl",
                "sport_title": "EPL",
                "commence_time": "2026-12-12T15:00:00Z",
                "home_team": "Team A",
                "away_team": "Team B",
                "bookmakers": [
                    {
                        "key": "test_bookmaker",
                        "title": "Test Bookmaker",
                        "last_update": "2026-12-10T12:00:00Z",
                        "markets": [
                            {
                                "key": "h2h",
                                "last_update": "2026-12-10T11:59:00Z",
                                "outcomes": [
                                    {"name": "Team A", "price": 2.0},
                                    {"name": "Team B", "price": 3.5},
                                    {"name": "Draw", "price": 3.2}
                                ]
                            }
                        ]
                    }
                ]
            }
        ]

        self.expected_columns = [
            "event_id",
            "sport_key",
            "sport_title",
            "commence_time",
            "home_team",
            "away_team",
            "bookmaker_key",
            "bookmaker_title",
            "bookmaker_last_update",
            "market_key",
            "market_last_update",
            "outcome_name",
            "price"
        ]

        self.expected_dtypes = {
            "event_id": "string",
            "sport_key": "string",
            "sport_title": "string",
            "commence_time": "datetime64[ns, UTC]",
            "home_team": "string",
            "away_team": "string",
            "bookmaker_key": "string",
            "bookmaker_title": "string",
            "bookmaker_last_update": "datetime64[ns, UTC]",
            "market_key": "string",
            "market_last_update": "datetime64[ns, UTC]",
            "outcome_name": "string",
            "price": "float64"
        }

    def test_successful_normalization(self):
        result = normalize_odds(self.raw_odds)

        self.assertIsInstance(result, pd.DataFrame)
        self.assertEqual(result.shape, (3, 13))
        self.assertEqual(
            result["outcome_name"].tolist(),
            ["Team A", "Team B", "Draw"]
        )
        self.assertEqual(
            result["price"].tolist(),
            [2.0, 3.5, 3.2]
        )

    def test_normalized_record_values(self):
        result = normalize_odds(self.raw_odds)

        expected_record = {
            "event_id": "TEST_EVENT_001",
            "sport_key": "soccer_epl",
            "sport_title": "EPL",
            "commence_time": pd.Timestamp(
                "2026-12-12T15:00:00Z"
            ),
            "home_team": "Team A",
            "away_team": "Team B",
            "bookmaker_key": "test_bookmaker",
            "bookmaker_title": "Test Bookmaker",
            "bookmaker_last_update": pd.Timestamp(
                "2026-12-10T12:00:00Z"
            ),
            "market_key": "h2h",
            "market_last_update": pd.Timestamp(
                "2026-12-10T11:59:00Z"
            ),
            "outcome_name": "Team A",
            "price": 2.0
        }

        self.assertEqual(
            result.iloc[0].to_dict(),
            expected_record
        )

    def test_column_order(self):
        result = normalize_odds(self.raw_odds)

        self.assertEqual(
            result.columns.tolist(),
            self.expected_columns
        )

    def test_data_types(self):
        result = normalize_odds(self.raw_odds)

        self.assertEqual(
            result.dtypes.astype(str).to_dict(),
            self.expected_dtypes
        )

    def test_empty_input(self):
        result = normalize_odds([])

        self.assertTrue(result.empty)
        self.assertEqual(result.shape, (0, 13))
        self.assertEqual(
            result.columns.tolist(),
            self.expected_columns
        )
        self.assertEqual(
            result.dtypes.astype(str).to_dict(),
            self.expected_dtypes
        )

    def test_empty_bookmakers(self):
        self.raw_odds[0]["bookmakers"] = []

        result = normalize_odds(self.raw_odds)

        self.assertEqual(result.shape, (0, 13))

    def test_empty_markets(self):
        self.raw_odds[0]["bookmakers"][0]["markets"] = []

        result = normalize_odds(self.raw_odds)

        self.assertEqual(result.shape, (0, 13))

    def test_empty_outcomes(self):
        self.raw_odds[0]["bookmakers"][0]["markets"][0][
            "outcomes"
        ] = []

        result = normalize_odds(self.raw_odds)

        self.assertEqual(result.shape, (0, 13))

    def test_unsupported_markets(self):
        for market_key in ["h2h_lay", "spreads", "totals"]:
            with self.subTest(market_key=market_key):
                raw_odds = deepcopy(self.raw_odds)

                raw_odds[0]["bookmakers"][0]["markets"][0][
                    "key"
                ] = market_key

                result = normalize_odds(raw_odds)

                self.assertEqual(result.shape, (0, 13))

    def test_mixed_markets(self):
        markets = self.raw_odds[0]["bookmakers"][0]["markets"]

        unsupported_market = deepcopy(markets[0])
        unsupported_market["key"] = "h2h_lay"

        markets.append(unsupported_market)

        result = normalize_odds(self.raw_odds)

        self.assertEqual(result.shape, (3, 13))
        self.assertEqual(
            result["market_key"].unique().tolist(),
            ["h2h"]
        )

    def test_multiple_events(self):
        second_event = deepcopy(self.raw_odds[0])
        second_event["id"] = "TEST_EVENT_002"

        self.raw_odds.append(second_event)

        result = normalize_odds(self.raw_odds)

        self.assertEqual(result.shape, (6, 13))
        self.assertEqual(result["event_id"].nunique(), 2)
        self.assertEqual(
            result.groupby("event_id").size().tolist(),
            [3, 3]
        )

    def test_multiple_bookmakers(self):
        bookmakers = self.raw_odds[0]["bookmakers"]

        second_bookmaker = deepcopy(bookmakers[0])
        second_bookmaker["key"] = "second_bookmaker"
        second_bookmaker["title"] = "Second Bookmaker"

        bookmakers.append(second_bookmaker)

        result = normalize_odds(self.raw_odds)

        self.assertEqual(result.shape, (6, 13))
        self.assertEqual(
            result["bookmaker_key"].nunique(),
            2
        )

    def test_invalid_input_type(self):
        invalid_inputs = [
            None,
            {},
            "invalid",
            123,
            1.5,
            True,
            ()
        ]

        for invalid_input in invalid_inputs:
            with self.subTest(value=invalid_input):
                with self.assertRaisesRegex(
                    TypeError,
                    "raw_odds must be a list"
                ):
                    normalize_odds(invalid_input)

    def test_missing_required_fields(self):
        missing_fields = [
            (["id"], "id"),
            (["bookmakers"], "bookmakers"),
            (["bookmakers", 0, "key"], "key"),
            (["bookmakers", 0, "markets"], "markets"),
            (
                ["bookmakers", 0, "markets", 0, "key"],
                "key"
            ),
            (
                ["bookmakers", 0, "markets", 0, "outcomes"],
                "outcomes"
            ),
            (
                [
                    "bookmakers", 0, "markets", 0,
                    "outcomes", 0, "name"
                ],
                "name"
            ),
            (
                [
                    "bookmakers", 0, "markets", 0,
                    "outcomes", 0, "price"
                ],
                "price"
            )
        ]

        for path, expected_key in missing_fields:
            with self.subTest(path=path):
                raw_odds = deepcopy(self.raw_odds)
                target = raw_odds[0]

                for element in path[:-1]:
                    target = target[element]

                del target[path[-1]]

                with self.assertRaises(KeyError) as context:
                    normalize_odds(raw_odds)

                self.assertEqual(
                    context.exception.args[0],
                    expected_key
                )

    def test_invalid_timestamps(self):
        timestamp_paths = [
            ["commence_time"],
            ["bookmakers", 0, "last_update"],
            ["bookmakers", 0, "markets", 0, "last_update"]
        ]

        for path in timestamp_paths:
            with self.subTest(path=path):
                raw_odds = deepcopy(self.raw_odds)
                target = raw_odds[0]

                for element in path[:-1]:
                    target = target[element]

                target[path[-1]] = "invalid_timestamp"

                with self.assertRaises(ValueError):
                    normalize_odds(raw_odds)

    def test_invalid_price(self):
        self.raw_odds[0]["bookmakers"][0]["markets"][0][
            "outcomes"
        ][0]["price"] = "invalid_price"

        with self.assertRaises(ValueError):
            normalize_odds(self.raw_odds)

    def test_integer_price_conversion(self):
        self.raw_odds[0]["bookmakers"][0]["markets"][0][
            "outcomes"
        ][0]["price"] = 2

        result = normalize_odds(self.raw_odds)

        self.assertEqual(str(result["price"].dtype), "float64")
        self.assertEqual(result.iloc[0]["price"], 2.0)

    def test_duplicate_preservation(self):
        outcomes = self.raw_odds[0]["bookmakers"][0][
            "markets"
        ][0]["outcomes"]

        outcomes.append(deepcopy(outcomes[0]))

        result = normalize_odds(self.raw_odds)

        self.assertEqual(result.shape, (4, 13))
        self.assertEqual(result.duplicated().sum(), 1)

    def test_input_immutability(self):
        original_data = deepcopy(self.raw_odds)

        normalize_odds(self.raw_odds)

        self.assertEqual(self.raw_odds, original_data)

    def test_deterministic_output(self):
        first_result = normalize_odds(self.raw_odds)
        second_result = normalize_odds(self.raw_odds)

        assert_frame_equal(first_result, second_result)

    def test_utc_timestamp_conversion(self):
        self.raw_odds[0]["commence_time"] = (
            "2026-12-12T16:00:00+01:00"
        )

        result = normalize_odds(self.raw_odds)

        self.assertEqual(
            result.iloc[0]["commence_time"],
            pd.Timestamp("2026-12-12T15:00:00Z")
        )


    def test_mixed_timestamp_formats(self):
        first_event = deepcopy(self.raw_odds[0])
        second_event = deepcopy(self.raw_odds[0])

        second_event["id"] = "TEST_EVENT_002"

        second_event["commence_time"] = (
            "2026-12-12T16:00:00+01:00"
        )

        second_event["bookmakers"][0]["last_update"] = (
            "2026-12-10T13:00:00+01:00"
        )

        second_event["bookmakers"][0]["markets"][0][
            "last_update"
        ] = "2026-12-10T13:59:00+02:00"

        result = normalize_odds([
            first_event,
            second_event
        ])

        expected_timestamps = {
            "commence_time": pd.Timestamp(
                "2026-12-12T15:00:00Z"
            ),
            "bookmaker_last_update": pd.Timestamp(
                "2026-12-10T12:00:00Z"
            ),
            "market_last_update": pd.Timestamp(
                "2026-12-10T11:59:00Z"
            )
        }

        self.assertEqual(result.shape, (6, 13))

        for column, expected in expected_timestamps.items():
            with self.subTest(column=column):
                self.assertEqual(
                    result[column].tolist(),
                    [expected] * 6
                )

                self.assertEqual(
                    str(result[column].dtype),
                    "datetime64[ns, UTC]"
                )


if __name__ == "__main__":
    unittest.main()
