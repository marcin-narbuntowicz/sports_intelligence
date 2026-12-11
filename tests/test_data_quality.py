
import unittest

import numpy as np
import pandas as pd
from pandas.testing import assert_frame_equal

from processing.data_quality import (
    ValidationResult,
    ValidationStats,
    validate_matches,
    validate_odds
)
from processing.odds_normalizer import normalize_odds
from processing.sportsdb_normalizer import normalize_matches


class TestDataQuality(unittest.TestCase):

    def setUp(self):
        self.raw_matches = [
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

        self.raw_odds = [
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
                                "last_update": "2026-12-10T11:59:00Z",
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

        self.matches = normalize_matches(self.raw_matches)
        self.odds = normalize_odds(self.raw_odds)

    def test_invalid_input_type(self):
        for validator in (validate_matches, validate_odds):
            for value in (None, [], {}, "invalid", 123):
                with self.subTest(
                    validator=validator.__name__,
                    value=value
                ):
                    with self.assertRaises(TypeError):
                        validator(value)

    def test_missing_columns(self):
        for validator, dataframe in (
            (validate_matches, self.matches),
            (validate_odds, self.odds)
        ):
            with self.subTest(validator=validator.__name__):
                invalid = dataframe.drop(columns=["event_id"])

                with self.assertRaises(ValueError):
                    validator(invalid)

    def test_unexpected_columns(self):
        for validator, dataframe in (
            (validate_matches, self.matches),
            (validate_odds, self.odds)
        ):
            with self.subTest(validator=validator.__name__):
                invalid = dataframe.copy()
                invalid["unexpected"] = "value"

                with self.assertRaises(ValueError):
                    validator(invalid)

    def test_duplicate_column_names(self):
        for validator, dataframe in (
            (validate_matches, self.matches),
            (validate_odds, self.odds)
        ):
            with self.subTest(validator=validator.__name__):
                invalid = pd.concat(
                    [dataframe, dataframe[["event_id"]]],
                    axis=1
                )

                with self.assertRaises(ValueError):
                    validator(invalid)

    def test_invalid_data_types(self):
        for validator, dataframe in (
            (validate_matches, self.matches),
            (validate_odds, self.odds)
        ):
            with self.subTest(validator=validator.__name__):
                invalid = dataframe.copy()
                invalid["event_id"] = (
                    invalid["event_id"].astype("object")
                )

                with self.assertRaises(TypeError):
                    validator(invalid)

    def test_empty_dataframes(self):
        for validator, dataframe in (
            (validate_matches, self.matches),
            (validate_odds, self.odds)
        ):
            with self.subTest(validator=validator.__name__):
                empty = dataframe.iloc[0:0].copy()
                result = validator(empty)

                self.assertTrue(result.accepted.empty)
                self.assertTrue(result.rejected.empty)

                self.assertEqual(
                    result.stats,
                    ValidationStats(0, 0, 0, 0, 0)
                )

                assert_frame_equal(result.accepted, empty)

                self.assertEqual(
                    list(result.rejected.columns),
                    list(empty.columns) + ["validation_reason"]
                )

                self.assertEqual(
                    str(result.rejected["validation_reason"].dtype),
                    "string"
                )

    def test_valid_matches(self):
        result = validate_matches(self.matches)

        assert_frame_equal(result.accepted, self.matches)
        self.assertTrue(result.rejected.empty)
        self.assertEqual(result.stats.accepted_rows, 1)

    def test_identical_teams(self):
        for team in ("Team A", "team a", "  TEAM A  "):
            with self.subTest(team=team):
                matches = self.matches.copy()
                matches.loc[0, "away_team"] = team

                result = validate_matches(matches)

                self.assertTrue(result.accepted.empty)
                self.assertEqual(
                    result.rejected.loc[0, "validation_reason"],
                    "identical_teams"
                )

    def test_identical_team_ids(self):
        matches = self.matches.copy()
        matches.loc[0, "away_team_id"] = "001001"

        result = validate_matches(matches)

        self.assertEqual(
            result.rejected.loc[0, "validation_reason"],
            "identical_team_ids"
        )

    def test_missing_optional_team_ids(self):
        for value in (pd.NA, "", "   "):
            with self.subTest(value=value):
                matches = self.matches.copy()
                matches.loc[0, "home_team_id"] = value
                matches.loc[0, "away_team_id"] = value

                result = validate_matches(matches)

                self.assertEqual(result.stats.accepted_rows, 1)
                self.assertTrue(result.rejected.empty)

    def test_negative_home_score(self):
        matches = self.matches.copy()
        matches.loc[0, "home_score"] = -1

        result = validate_matches(matches)

        self.assertEqual(
            result.rejected.loc[0, "validation_reason"],
            "negative_home_score"
        )

    def test_negative_away_score(self):
        matches = self.matches.copy()
        matches.loc[0, "away_score"] = -1

        result = validate_matches(matches)

        self.assertEqual(
            result.rejected.loc[0, "validation_reason"],
            "negative_away_score"
        )

    def test_invalid_round(self):
        for value in (0, -1, -10):
            with self.subTest(value=value):
                matches = self.matches.copy()
                matches.loc[0, "round"] = value

                result = validate_matches(matches)

                self.assertEqual(
                    result.rejected.loc[0, "validation_reason"],
                    "invalid_round"
                )

    def test_valid_optional_numeric_values(self):
        for value in (0, 2, pd.NA):
            with self.subTest(value=value):
                matches = self.matches.copy()
                matches.loc[0, "home_score"] = value
                matches.loc[0, "away_score"] = value
                matches.loc[0, "round"] = pd.NA

                result = validate_matches(matches)

                self.assertEqual(result.stats.accepted_rows, 1)
                self.assertTrue(result.rejected.empty)

    def test_multiple_match_validation_failures(self):
        matches = self.matches.copy()

        matches.loc[0, "away_team"] = "Team A"
        matches.loc[0, "away_team_id"] = "001001"
        matches.loc[0, "home_score"] = -1
        matches.loc[0, "away_score"] = -2
        matches.loc[0, "round"] = 0

        result = validate_matches(matches)

        expected_reasons = (
            "identical_teams;"
            "identical_team_ids;"
            "negative_home_score;"
            "negative_away_score;"
            "invalid_round"
        )

        self.assertEqual(
            result.rejected.loc[0, "validation_reason"],
            expected_reasons
        )

        self.assertEqual(result.stats.rejected_rows, 1)
        self.assertEqual(result.stats.record_failure_rows, 1)
        self.assertEqual(result.stats.market_failure_rows, 0)


    def test_valid_odds(self):
        result = validate_odds(self.odds)

        assert_frame_equal(result.accepted, self.odds)
        self.assertTrue(result.rejected.empty)
        self.assertEqual(result.stats.accepted_rows, 3)

    def test_invalid_decimal_prices(self):
        for price in (1.0, 0.8, 0.0, -2.0):
            with self.subTest(price=price):
                odds = self.odds.copy()
                odds.loc[0, "price"] = price

                result = validate_odds(odds)

                self.assertEqual(result.stats.rejected_rows, 3)
                self.assertEqual(result.stats.record_failure_rows, 1)

                self.assertEqual(
                    result.rejected.loc[0, "validation_reason"],
                    "invalid_price;incomplete_market"
                )

    def test_non_finite_prices(self):
        for price in (np.inf, -np.inf, np.nan):
            with self.subTest(price=price):
                odds = self.odds.copy()
                odds.loc[0, "price"] = price

                result = validate_odds(odds)

                self.assertEqual(result.stats.rejected_rows, 3)

                self.assertEqual(
                    result.rejected.loc[0, "validation_reason"],
                    "non_finite_price;incomplete_market"
                )

    def test_identical_odds_teams(self):
        odds = self.odds.copy()
        odds.loc[:, "away_team"] = "Team A"

        result = validate_odds(odds)

        self.assertEqual(result.stats.rejected_rows, 3)
        self.assertEqual(result.stats.record_failure_rows, 3)

        for reason in result.rejected["validation_reason"]:
            self.assertIn("identical_teams", reason.split(";"))

    def test_unsupported_market(self):
        for market in ("h2h_lay", "spreads", "totals"):
            with self.subTest(market=market):
                odds = self.odds.copy()
                odds.loc[:, "market_key"] = market

                result = validate_odds(odds)

                self.assertEqual(result.stats.rejected_rows, 3)

                for reason in result.rejected["validation_reason"]:
                    self.assertIn(
                        "unsupported_market",
                        reason.split(";")
                    )

    def test_invalid_outcome(self):
        for outcome in ("Team C", "Over 2.5", "Home"):
            with self.subTest(outcome=outcome):
                odds = self.odds.copy()
                odds.loc[0, "outcome_name"] = outcome

                result = validate_odds(odds)

                self.assertEqual(result.stats.rejected_rows, 3)

                self.assertEqual(
                    result.rejected.loc[0, "validation_reason"],
                    "invalid_outcome;incomplete_market"
                )

    def test_normalized_outcome_comparison(self):
        odds = self.odds.copy()

        odds.loc[0, "outcome_name"] = "  TEAM A  "
        odds.loc[1, "outcome_name"] = "team b"
        odds.loc[2, "outcome_name"] = "DRAW"

        result = validate_odds(odds)

        self.assertEqual(result.stats.accepted_rows, 3)
        assert_frame_equal(result.accepted, odds)

    def test_valid_odds(self):
        result = validate_odds(self.odds)

        assert_frame_equal(result.accepted, self.odds)
        self.assertTrue(result.rejected.empty)
        self.assertEqual(result.stats.accepted_rows, 3)

    def test_invalid_decimal_prices(self):
        for price in (1.0, 0.8, 0.0, -2.0):
            with self.subTest(price=price):
                odds = self.odds.copy()
                odds.loc[0, "price"] = price

                result = validate_odds(odds)

                self.assertEqual(result.stats.rejected_rows, 3)
                self.assertEqual(result.stats.record_failure_rows, 1)

                self.assertEqual(
                    result.rejected.loc[0, "validation_reason"],
                    "invalid_price;incomplete_market"
                )

    def test_non_finite_prices(self):
        for price in (np.inf, -np.inf, np.nan):
            with self.subTest(price=price):
                odds = self.odds.copy()
                odds.loc[0, "price"] = price

                result = validate_odds(odds)

                self.assertEqual(result.stats.rejected_rows, 3)

                self.assertEqual(
                    result.rejected.loc[0, "validation_reason"],
                    "non_finite_price;incomplete_market"
                )

    def test_identical_odds_teams(self):
        odds = self.odds.copy()
        odds.loc[:, "away_team"] = "Team A"

        result = validate_odds(odds)

        self.assertEqual(result.stats.rejected_rows, 3)
        self.assertEqual(result.stats.record_failure_rows, 3)

        for reason in result.rejected["validation_reason"]:
            self.assertIn("identical_teams", reason.split(";"))

    def test_unsupported_market(self):
        for market in ("h2h_lay", "spreads", "totals"):
            with self.subTest(market=market):
                odds = self.odds.copy()
                odds.loc[:, "market_key"] = market

                result = validate_odds(odds)

                self.assertEqual(result.stats.rejected_rows, 3)

                for reason in result.rejected["validation_reason"]:
                    self.assertIn(
                        "unsupported_market",
                        reason.split(";")
                    )

    def test_invalid_outcome(self):
        for outcome in ("Team C", "Over 2.5", "Home"):
            with self.subTest(outcome=outcome):
                odds = self.odds.copy()
                odds.loc[0, "outcome_name"] = outcome

                result = validate_odds(odds)

                self.assertEqual(result.stats.rejected_rows, 3)

                self.assertEqual(
                    result.rejected.loc[0, "validation_reason"],
                    "invalid_outcome;incomplete_market"
                )

    def test_normalized_outcome_comparison(self):
        odds = self.odds.copy()

        odds.loc[0, "outcome_name"] = "  TEAM A  "
        odds.loc[1, "outcome_name"] = "team b"
        odds.loc[2, "outcome_name"] = "DRAW"

        result = validate_odds(odds)

        self.assertEqual(result.stats.accepted_rows, 3)
        assert_frame_equal(result.accepted, odds)


    def test_complete_three_way_market(self):
        result = validate_odds(self.odds)

        self.assertEqual(result.stats.accepted_rows, 3)
        self.assertEqual(result.stats.market_failure_rows, 0)

    def test_missing_draw_outcome(self):
        odds = self.odds.iloc[:2].copy()

        result = validate_odds(odds)

        self.assertTrue(result.accepted.empty)
        self.assertEqual(result.stats.rejected_rows, 2)
        self.assertEqual(result.stats.record_failure_rows, 0)
        self.assertEqual(result.stats.market_failure_rows, 2)

        self.assertTrue(
            result.rejected["validation_reason"]
            .eq("incomplete_market").all()
        )

    def test_missing_team_outcome(self):
        for index in (0, 1):
            with self.subTest(index=index):
                odds = self.odds.drop(index=index)

                result = validate_odds(odds)

                self.assertEqual(result.stats.accepted_rows, 0)
                self.assertEqual(result.stats.rejected_rows, 2)

    def test_complete_two_way_market(self):
        for sport in (
            "volleyball_test",
            "tennis_test",
            "basketball_test"
        ):
            with self.subTest(sport=sport):
                odds = self.odds.iloc[:2].copy()
                odds.loc[:, "sport_key"] = sport

                result = validate_odds(odds)

                self.assertEqual(result.stats.accepted_rows, 2)
                self.assertTrue(result.rejected.empty)

    def test_incomplete_two_way_market(self):
        odds = self.odds.iloc[:1].copy()
        odds.loc[:, "sport_key"] = "volleyball_test"

        result = validate_odds(odds)

        self.assertEqual(result.stats.rejected_rows, 1)

        self.assertEqual(
            result.rejected.loc[0, "validation_reason"],
            "incomplete_market"
        )

    def test_duplicate_semantic_outcomes(self):
        duplicate = self.odds.iloc[:1].copy()
        duplicate["outcome_name"] = "  TEAM A  "

        odds = pd.concat(
            [self.odds, duplicate],
            ignore_index=True
        )

        result = validate_odds(odds)

        self.assertEqual(result.stats.accepted_rows, 0)
        self.assertEqual(result.stats.rejected_rows, 4)
        self.assertEqual(result.stats.record_failure_rows, 0)
        self.assertEqual(result.stats.market_failure_rows, 4)

    def test_inconsistent_market_teams(self):
        for column in ("home_team", "away_team"):
            with self.subTest(column=column):
                odds = self.odds.copy()
                odds.loc[2, column] = "Team C"

                result = validate_odds(odds)

                self.assertEqual(result.stats.rejected_rows, 3)

                self.assertTrue(
                    result.rejected["validation_reason"]
                    .eq("inconsistent_market").all()
                )

    def test_inconsistent_market_sport(self):
        odds = self.odds.copy()
        odds.loc[2, "sport_key"] = "soccer_other"

        result = validate_odds(odds)

        self.assertEqual(result.stats.rejected_rows, 3)

        self.assertTrue(
            result.rejected["validation_reason"]
            .eq("inconsistent_market").all()
        )

    def test_inconsistent_market_commence_time(self):
        odds = self.odds.copy()

        odds.loc[2, "commence_time"] = pd.Timestamp(
            "2026-12-12T16:00:00Z"
        )

        result = validate_odds(odds)

        self.assertEqual(result.stats.rejected_rows, 3)

        self.assertTrue(
            result.rejected["validation_reason"]
            .eq("inconsistent_market").all()
        )


    def test_historical_odds_preserved(self):
        historical = self.odds.copy()

        historical["market_last_update"] = (
            historical["market_last_update"]
            - pd.Timedelta(hours=1)
        )

        historical.loc[0, "price"] = 2.2

        odds = pd.concat(
            [historical, self.odds],
            ignore_index=True
        )

        result = validate_odds(odds)

        self.assertEqual(result.stats.accepted_rows, 6)
        self.assertTrue(result.rejected.empty)

        assert_frame_equal(result.accepted, odds)

    def test_invalid_historical_snapshot_isolation(self):
        historical = self.odds.copy()

        historical["market_last_update"] = (
            historical["market_last_update"]
            - pd.Timedelta(hours=1)
        )

        historical.loc[0, "price"] = 0.8

        odds = pd.concat(
            [historical, self.odds],
            ignore_index=True
        )

        result = validate_odds(odds)

        self.assertEqual(result.stats.accepted_rows, 3)
        self.assertEqual(result.stats.rejected_rows, 3)

        assert_frame_equal(result.accepted, self.odds)

    def test_market_group_isolation(self):
        for column, value in (
            ("bookmaker_key", "other_bookmaker"),
            ("event_id", "ODDS_EVENT_002")
        ):
            with self.subTest(column=column):
                invalid_group = self.odds.iloc[:2].copy()
                invalid_group[column] = value

                odds = pd.concat(
                    [self.odds, invalid_group],
                    ignore_index=True
                )

                result = validate_odds(odds)

                self.assertEqual(result.stats.accepted_rows, 3)
                self.assertEqual(result.stats.rejected_rows, 2)

                assert_frame_equal(result.accepted, self.odds)


    def test_structured_return_type(self):
        for validator, dataframe in (
            (validate_matches, self.matches),
            (validate_odds, self.odds)
        ):
            with self.subTest(validator=validator.__name__):
                result = validator(dataframe)

                self.assertIsInstance(result, ValidationResult)
                self.assertIsInstance(result.stats, ValidationStats)
                self.assertIsInstance(result.accepted, pd.DataFrame)
                self.assertIsInstance(result.rejected, pd.DataFrame)

    def test_output_schema_preservation(self):
        matches = self.matches.copy()
        matches.loc[0, "home_score"] = -1

        odds = self.odds.copy()
        odds.loc[0, "price"] = 0.8

        for validator, dataframe in (
            (validate_matches, matches),
            (validate_odds, odds)
        ):
            with self.subTest(validator=validator.__name__):
                result = validator(dataframe)

                self.assertEqual(
                    list(result.accepted.columns),
                    list(dataframe.columns)
                )

                self.assertEqual(
                    list(result.rejected.columns),
                    list(dataframe.columns) + ["validation_reason"]
                )

                self.assertEqual(
                    result.accepted.dtypes.to_dict(),
                    dataframe.dtypes.to_dict()
                )

                self.assertEqual(
                    result.rejected[dataframe.columns]
                    .dtypes.to_dict(),
                    dataframe.dtypes.to_dict()
                )

                self.assertEqual(
                    str(result.rejected["validation_reason"].dtype),
                    "string"
                )

    def test_validation_reconciliation(self):
        invalid_group = self.odds.copy()
        invalid_group["bookmaker_key"] = "invalid_bookmaker"
        invalid_group.loc[0, "price"] = 0.8

        odds = pd.concat(
            [self.odds, invalid_group],
            ignore_index=True
        )

        result = validate_odds(odds)

        self.assertEqual(
            result.stats,
            ValidationStats(
                input_rows=6,
                accepted_rows=3,
                rejected_rows=3,
                record_failure_rows=1,
                market_failure_rows=3
            )
        )

        self.assertEqual(
            result.stats.input_rows,
            result.stats.accepted_rows
            + result.stats.rejected_rows
        )

    def test_immutability_and_deterministic_output(self):
        matches = self.matches.copy()
        matches.loc[0, "home_score"] = -1

        odds = self.odds.copy()
        odds.loc[0, "price"] = 0.8

        for validator, dataframe in (
            (validate_matches, matches),
            (validate_odds, odds)
        ):
            with self.subTest(validator=validator.__name__):
                original = dataframe.copy(deep=True)

                first = validator(dataframe)
                second = validator(dataframe)

                assert_frame_equal(dataframe, original)

                assert_frame_equal(
                    first.accepted,
                    second.accepted
                )

                assert_frame_equal(
                    first.rejected,
                    second.rejected
                )

                self.assertEqual(first.stats, second.stats)


    def test_valid_price_boundary(self):
        for price in (1.0001, 1.01, 1000.0):
            with self.subTest(price=price):
                odds = self.odds.copy()
                odds.loc[0, "price"] = price

                result = validate_odds(odds)

                self.assertEqual(result.stats.accepted_rows, 3)
                self.assertTrue(result.rejected.empty)

    def test_non_football_market_with_draw(self):
        odds = self.odds.copy()
        odds.loc[:, "sport_key"] = "handball_test"

        result = validate_odds(odds)

        self.assertEqual(result.stats.accepted_rows, 3)
        self.assertTrue(result.rejected.empty)

    def test_multiple_odds_validation_failures(self):
        odds = self.odds.copy()

        odds.loc[0, "price"] = 0.8
        odds.loc[0, "outcome_name"] = "Team C"

        result = validate_odds(odds)

        self.assertEqual(result.stats.accepted_rows, 0)
        self.assertEqual(result.stats.rejected_rows, 3)
        self.assertEqual(result.stats.record_failure_rows, 1)
        self.assertEqual(result.stats.market_failure_rows, 3)

        self.assertEqual(
            result.rejected.loc[0, "validation_reason"],
            "invalid_price;invalid_outcome;incomplete_market"
        )

    def test_equivalent_market_team_names(self):
        odds = self.odds.copy()

        odds.loc[1, "home_team"] = "  TEAM A  "
        odds.loc[2, "away_team"] = "team b"

        result = validate_odds(odds)

        self.assertEqual(result.stats.accepted_rows, 3)
        self.assertTrue(result.rejected.empty)

        assert_frame_equal(result.accepted, odds)

    def test_non_standard_dataframe_index(self):
        odds = self.odds.copy()
        odds.index = [10, 10, 30]

        result = validate_odds(odds)

        self.assertEqual(result.stats.accepted_rows, 3)
        self.assertTrue(result.rejected.empty)

        assert_frame_equal(
            result.accepted,
            odds.reset_index(drop=True)
        )

    def test_reordered_input_columns(self):
        for validator, dataframe in (
            (validate_matches, self.matches),
            (validate_odds, self.odds)
        ):
            with self.subTest(validator=validator.__name__):
                reordered = dataframe[
                    list(reversed(dataframe.columns))
                ].copy()

                result = validator(reordered)

                assert_frame_equal(
                    result.accepted,
                    dataframe
                )

                self.assertTrue(result.rejected.empty)


if __name__ == "__main__":
    unittest.main()
