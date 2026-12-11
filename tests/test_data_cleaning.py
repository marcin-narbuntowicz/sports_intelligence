
import unittest

import pandas as pd
from pandas.testing import assert_frame_equal

from processing.data_cleaning import (
    CleaningResult,
    CleaningStats,
    clean_matches,
    clean_odds
)
from processing.sportsdb_normalizer import normalize_matches
from processing.odds_normalizer import normalize_odds


class TestDataCleaning(unittest.TestCase):

    def setUp(self):
        raw_matches = [
            {
                "idEvent": "TEST_EVENT_001",
                "idLeague": "4328",
                "strLeague": "English Premier League",
                "strSport": "Soccer",
                "strSeason": "2026-2027",
                "strHomeTeam": "Team A",
                "strAwayTeam": "Team B",
                "idHomeTeam": "001001",
                "idAwayTeam": "001002",
                "strTimestamp": "2026-12-12T15:00:00Z",
                "intRound": "15",
                "intHomeScore": None,
                "intAwayScore": None,
                "strStatus": "NS",
                "strVenue": "Test Stadium",
                "strCountry": "England"
            }
        ]

        raw_odds = [
            {
                "id": "ODDS_EVENT_001",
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
                                "last_update": (
                                    "2026-12-10T11:59:00Z"
                                ),
                                "outcomes": [
                                    {
                                        "name": "Team A",
                                        "price": 2.0
                                    },
                                    {
                                        "name": "Team B",
                                        "price": 3.5
                                    },
                                    {
                                        "name": "Draw",
                                        "price": 3.2
                                    }
                                ]
                            }
                        ]
                    }
                ]
            }
        ]

        self.matches = normalize_matches(raw_matches)
        self.odds = normalize_odds(raw_odds)



    def test_valid_matches(self):
        result = clean_matches(self.matches)

        self.assertEqual(len(result.accepted), 1)
        self.assertTrue(result.rejected.empty)

        assert_frame_equal(
            result.accepted,
            self.matches
        )

    def test_valid_odds(self):
        result = clean_odds(self.odds)

        self.assertEqual(len(result.accepted), 3)
        self.assertTrue(result.rejected.empty)

        assert_frame_equal(
            result.accepted,
            self.odds
        )

    def test_invalid_input_type(self):
        invalid_inputs = [
            None, [], {}, "invalid", 123, True
        ]

        for cleaner in [clean_matches, clean_odds]:
            for value in invalid_inputs:
                with self.subTest(
                    cleaner=cleaner.__name__,
                    value=value
                ):
                    with self.assertRaises(TypeError):
                        cleaner(value)

    def test_missing_columns(self):
        for cleaner, dataframe in [
            (clean_matches, self.matches),
            (clean_odds, self.odds)
        ]:
            with self.subTest(cleaner=cleaner.__name__):
                invalid = dataframe.drop(
                    columns=["event_id"]
                )

                with self.assertRaisesRegex(
                    ValueError,
                    "Missing required columns"
                ):
                    cleaner(invalid)

    def test_unexpected_columns(self):
        for cleaner, dataframe in [
            (clean_matches, self.matches),
            (clean_odds, self.odds)
        ]:
            with self.subTest(cleaner=cleaner.__name__):
                invalid = dataframe.assign(
                    unexpected_column="test"
                )

                with self.assertRaisesRegex(
                    ValueError,
                    "Unexpected columns"
                ):
                    cleaner(invalid)

    def test_duplicate_column_names(self):
        invalid = pd.concat(
            [
                self.matches,
                self.matches[["event_id"]]
            ],
            axis=1
        )

        with self.assertRaisesRegex(
            ValueError,
            "Duplicate column names"
        ):
            clean_matches(invalid)

    def test_empty_dataframes(self):
        for cleaner, dataframe in [
            (clean_matches, self.matches),
            (clean_odds, self.odds)
        ]:
            with self.subTest(cleaner=cleaner.__name__):
                empty = dataframe.iloc[0:0].copy()

                result = cleaner(empty)

                self.assertTrue(result.accepted.empty)
                self.assertTrue(result.rejected.empty)

                self.assertEqual(
                    result.stats,
                    CleaningStats(0, 0, 0, 0, 0, 0)
                )

                assert_frame_equal(
                    result.accepted,
                    empty
                )

    def test_missing_critical_match_fields(self):
        critical_columns = [
            "event_id",
            "league_id",
            "sport",
            "home_team",
            "away_team",
            "commence_time"
        ]

        for column in critical_columns:
            with self.subTest(column=column):
                dataframe = self.matches.copy()

                dataframe.loc[0, column] = pd.NA

                result = clean_matches(dataframe)

                self.assertTrue(result.accepted.empty)
                self.assertEqual(len(result.rejected), 1)

                self.assertEqual(
                    result.rejected.loc[
                        0, "rejection_reason"
                    ],
                    "missing_critical_values"
                )

                self.assertEqual(
                    result.stats.missing_value_rows,
                    1
                )

    def test_missing_critical_odds_fields(self):
        critical_columns = [
            "event_id",
            "sport_key",
            "commence_time",
            "home_team",
            "away_team",
            "bookmaker_key",
            "market_key",
            "market_last_update",
            "outcome_name",
            "price"
        ]

        for column in critical_columns:
            with self.subTest(column=column):
                dataframe = self.odds.copy()

                dataframe.loc[0, column] = pd.NA

                result = clean_odds(dataframe)

                self.assertEqual(len(result.accepted), 2)
                self.assertEqual(len(result.rejected), 1)

                self.assertEqual(
                    result.stats.missing_value_rows,
                    1
                )

                self.assertEqual(
                    result.rejected.loc[
                        0, "rejection_reason"
                    ],
                    "missing_critical_values"
                )

    def test_empty_strings(self):
        dataframe = self.matches.copy()

        dataframe.loc[0, "home_team"] = ""

        result = clean_matches(dataframe)

        self.assertEqual(len(result.rejected), 1)
        self.assertEqual(result.stats.missing_value_rows, 1)

    def test_whitespace_strings(self):
        for value in ["   ", "\t", "\n", " \t\n "]:
            with self.subTest(value=value):
                dataframe = self.matches.copy()

                dataframe.loc[0, "away_team"] = value

                result = clean_matches(dataframe)

                self.assertEqual(len(result.rejected), 1)
                self.assertTrue(result.accepted.empty)

    def test_optional_match_fields_preserved(self):
        dataframe = self.matches.copy()

        optional_columns = [
            "league_name",
            "season",
            "home_team_id",
            "away_team_id",
            "round",
            "home_score",
            "away_score",
            "status",
            "venue",
            "country"
        ]

        for column in optional_columns:
            dataframe.loc[0, column] = pd.NA

        result = clean_matches(dataframe)

        self.assertEqual(len(result.accepted), 1)
        self.assertTrue(result.rejected.empty)

        assert_frame_equal(
            result.accepted,
            dataframe
        )

    def test_optional_odds_fields_preserved(self):
        dataframe = self.odds.copy()

        optional_columns = [
            "sport_title",
            "bookmaker_title",
            "bookmaker_last_update"
        ]

        for column in optional_columns:
            dataframe.loc[0, column] = pd.NA

        result = clean_odds(dataframe)

        self.assertEqual(len(result.accepted), 3)
        self.assertTrue(result.rejected.empty)

        assert_frame_equal(
            result.accepted,
            dataframe
        )

    def test_zero_is_not_missing(self):
        dataframe = self.odds.copy()

        dataframe.loc[0, "price"] = 0.0

        result = clean_odds(dataframe)

        self.assertEqual(len(result.accepted), 3)
        self.assertEqual(result.stats.missing_value_rows, 0)

        self.assertEqual(
            result.accepted.loc[0, "price"],
            0.0
        )


    def test_exact_match_duplicates(self):
        dataframe = pd.concat(
            [self.matches, self.matches],
            ignore_index=True
        )

        result = clean_matches(dataframe)

        self.assertEqual(len(result.accepted), 1)
        self.assertTrue(result.rejected.empty)

        self.assertEqual(
            result.stats.exact_duplicates_removed,
            1
        )

        assert_frame_equal(
            result.accepted,
            self.matches
        )

    def test_exact_odds_duplicates(self):
        dataframe = pd.concat(
            [self.odds, self.odds],
            ignore_index=True
        )

        result = clean_odds(dataframe)

        self.assertEqual(len(result.accepted), 3)
        self.assertTrue(result.rejected.empty)

        self.assertEqual(
            result.stats.exact_duplicates_removed,
            3
        )

        assert_frame_equal(
            result.accepted,
            self.odds
        )

    def test_conflicting_match_identity(self):
        conflicting = self.matches.copy()

        conflicting.loc[0, "away_team"] = "Team C"

        dataframe = pd.concat(
            [self.matches, conflicting],
            ignore_index=True
        )

        result = clean_matches(dataframe)

        self.assertTrue(result.accepted.empty)
        self.assertEqual(len(result.rejected), 2)

        self.assertEqual(
            result.stats.conflicting_rows,
            2
        )

        self.assertTrue(
            result.rejected["rejection_reason"]
            .eq("conflicting_identity_key")
            .all()
        )

    def test_conflicting_odds_identity(self):
        conflicting = self.odds.iloc[[0]].copy()

        conflicting.loc[0, "price"] = 2.5

        dataframe = pd.concat(
            [self.odds, conflicting],
            ignore_index=True
        )

        result = clean_odds(dataframe)

        self.assertEqual(len(result.accepted), 2)
        self.assertEqual(len(result.rejected), 2)

        self.assertEqual(
            result.stats.conflicting_rows,
            2
        )

        self.assertEqual(
            set(result.rejected["price"]),
            {2.0, 2.5}
        )

    def test_distinct_match_ids_preserved(self):
        second_event = self.matches.copy()

        second_event.loc[0, "event_id"] = "TEST_EVENT_002"

        dataframe = pd.concat(
            [self.matches, second_event],
            ignore_index=True
        )

        result = clean_matches(dataframe)

        self.assertEqual(len(result.accepted), 2)
        self.assertTrue(result.rejected.empty)

        self.assertEqual(
            result.stats.exact_duplicates_removed,
            0
        )


    def test_historical_odds_preserved(self):
        historical = self.odds.copy()

        historical["market_last_update"] = (
            historical["market_last_update"]
            + pd.Timedelta(hours=1)
        )

        historical["price"] = historical["price"] + 0.1

        dataframe = pd.concat(
            [self.odds, historical],
            ignore_index=True
        )

        result = clean_odds(dataframe)

        self.assertEqual(len(result.accepted), 6)
        self.assertTrue(result.rejected.empty)

        self.assertEqual(
            result.stats.conflicting_rows,
            0
        )

        self.assertEqual(
            result.stats.exact_duplicates_removed,
            0
        )

    def test_distinct_bookmakers_preserved(self):
        second_bookmaker = self.odds.copy()

        second_bookmaker["bookmaker_key"] = (
            "second_bookmaker"
        )

        dataframe = pd.concat(
            [self.odds, second_bookmaker],
            ignore_index=True
        )

        result = clean_odds(dataframe)

        self.assertEqual(len(result.accepted), 6)
        self.assertTrue(result.rejected.empty)

    def test_distinct_outcomes_preserved(self):
        result = clean_odds(self.odds)

        self.assertEqual(
            set(result.accepted["outcome_name"]),
            {"Team A", "Team B", "Draw"}
        )

        self.assertEqual(
            result.stats.conflicting_rows,
            0
        )

        self.assertEqual(
            result.stats.exact_duplicates_removed,
            0
        )


    def test_structured_return_type(self):
        result = clean_matches(self.matches)

        self.assertIsInstance(result, CleaningResult)
        self.assertIsInstance(result.stats, CleaningStats)

        self.assertIsInstance(
            result.accepted,
            pd.DataFrame
        )

        self.assertIsInstance(
            result.rejected,
            pd.DataFrame
        )

    def test_accepted_schema_preservation(self):
        for cleaner, dataframe in [
            (clean_matches, self.matches),
            (clean_odds, self.odds)
        ]:
            with self.subTest(cleaner=cleaner.__name__):
                result = cleaner(dataframe)

                self.assertEqual(
                    result.accepted.columns.tolist(),
                    dataframe.columns.tolist()
                )

                self.assertEqual(
                    result.accepted.dtypes.tolist(),
                    dataframe.dtypes.tolist()
                )

    def test_rejected_schema(self):
        dataframe = self.matches.copy()

        dataframe.loc[0, "home_team"] = pd.NA

        result = clean_matches(dataframe)

        expected_columns = [
            *self.matches.columns,
            "rejection_reason"
        ]

        self.assertEqual(
            result.rejected.columns.tolist(),
            expected_columns
        )

        self.assertEqual(
            str(result.rejected["rejection_reason"].dtype),
            "string"
        )

        self.assertEqual(
            result.rejected.drop(
                columns=["rejection_reason"]
            ).dtypes.tolist(),
            dataframe.dtypes.tolist()
        )

    def test_index_reset(self):
        dataframe = self.odds.copy()

        dataframe.index = [10, 10, 20]

        result = clean_odds(dataframe)

        self.assertEqual(
            result.accepted.index.tolist(),
            [0, 1, 2]
        )

        self.assertEqual(len(result.accepted), 3)


    def test_mixed_data_reconciliation(self):
        accepted = self.matches.copy()

        duplicate = self.matches.copy()

        missing = self.matches.copy()
        missing.loc[0, "event_id"] = "TEST_EVENT_002"
        missing.loc[0, "home_team"] = pd.NA

        conflict_a = self.matches.copy()
        conflict_a.loc[0, "event_id"] = "TEST_EVENT_003"

        conflict_b = conflict_a.copy()
        conflict_b.loc[0, "away_team"] = "Team C"

        dataframe = pd.concat(
            [
                accepted,
                duplicate,
                missing,
                conflict_a,
                conflict_b
            ],
            ignore_index=True
        )

        result = clean_matches(dataframe)

        expected_stats = CleaningStats(
            input_rows=5,
            accepted_rows=1,
            rejected_rows=3,
            missing_value_rows=1,
            exact_duplicates_removed=1,
            conflicting_rows=2
        )

        self.assertEqual(
            result.stats,
            expected_stats
        )

        self.assertEqual(
            result.stats.input_rows,
            result.stats.accepted_rows
            + result.stats.rejected_rows
            + result.stats.exact_duplicates_removed
        )

        self.assertEqual(
            result.stats.rejected_rows,
            result.stats.missing_value_rows
            + result.stats.conflicting_rows
        )

        self.assertEqual(len(result.accepted), 1)
        self.assertEqual(len(result.rejected), 3)

    def test_missing_values_before_duplicates(self):
        missing = self.matches.copy()

        missing.loc[0, "home_team"] = pd.NA

        dataframe = pd.concat(
            [missing, missing],
            ignore_index=True
        )

        result = clean_matches(dataframe)

        self.assertTrue(result.accepted.empty)

        self.assertEqual(
            result.stats.missing_value_rows,
            2
        )

        self.assertEqual(
            result.stats.exact_duplicates_removed,
            0
        )

        self.assertEqual(
            result.stats.rejected_rows,
            2
        )


    def test_input_immutability(self):
        for cleaner, dataframe in [
            (clean_matches, self.matches),
            (clean_odds, self.odds)
        ]:
            with self.subTest(cleaner=cleaner.__name__):
                dataframe = pd.concat(
                    [dataframe, dataframe],
                    ignore_index=True
                )

                original = dataframe.copy(deep=True)

                result = cleaner(dataframe)

                assert_frame_equal(
                    dataframe,
                    original
                )

                result.accepted.loc[0, "home_team"] = (
                    "Modified Team"
                )

                assert_frame_equal(
                    dataframe,
                    original
                )

    def test_deterministic_output(self):
        for cleaner, dataframe in [
            (clean_matches, self.matches),
            (clean_odds, self.odds)
        ]:
            with self.subTest(cleaner=cleaner.__name__):
                dataframe = pd.concat(
                    [dataframe, dataframe],
                    ignore_index=True
                )

                first_result = cleaner(dataframe)
                second_result = cleaner(dataframe)

                assert_frame_equal(
                    first_result.accepted,
                    second_result.accepted
                )

                assert_frame_equal(
                    first_result.rejected,
                    second_result.rejected
                )

                self.assertEqual(
                    first_result.stats,
                    second_result.stats
                )


if __name__ == "__main__":
    unittest.main()
