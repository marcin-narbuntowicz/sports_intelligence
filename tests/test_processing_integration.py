
import unittest
from copy import deepcopy

import pandas as pd
from pandas.testing import assert_frame_equal

from processing.sportsdb_normalizer import normalize_matches
from processing.odds_normalizer import normalize_odds
from processing.data_cleaning import clean_matches, clean_odds
from processing.data_quality import validate_matches, validate_odds


class TestProcessingIntegration(unittest.TestCase):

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
                "strTimestamp": "2026-12-12T15:00:00",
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

    def _process_matches(self, raw_matches):
        normalized = normalize_matches(raw_matches)
        cleaning = clean_matches(normalized)
        validation = validate_matches(cleaning.accepted)

        return normalized, cleaning, validation

    def _process_odds(self, raw_odds):
        normalized = normalize_odds(raw_odds)
        cleaning = clean_odds(normalized)
        validation = validate_odds(cleaning.accepted)

        return normalized, cleaning, validation


    def test_valid_sportsdb_pipeline(self):
        normalized, cleaning, validation = (
            self._process_matches(self.raw_matches)
        )

        self.assertEqual(len(normalized), 1)
        self.assertEqual(cleaning.stats.accepted_rows, 1)
        self.assertEqual(validation.stats.accepted_rows, 1)

        self.assertTrue(cleaning.rejected.empty)
        self.assertTrue(validation.rejected.empty)

        assert_frame_equal(
            validation.accepted,
            normalized
        )

        self.assertEqual(
            validation.accepted.loc[0, "commence_time"],
            pd.Timestamp("2026-12-12T15:00:00Z")
        )

    def test_valid_odds_pipeline(self):
        normalized, cleaning, validation = (
            self._process_odds(self.raw_odds)
        )

        self.assertEqual(len(normalized), 3)
        self.assertEqual(cleaning.stats.accepted_rows, 3)
        self.assertEqual(validation.stats.accepted_rows, 3)

        self.assertTrue(cleaning.rejected.empty)
        self.assertTrue(validation.rejected.empty)

        assert_frame_equal(
            validation.accepted,
            normalized
        )

        self.assertEqual(
            set(validation.accepted["outcome_name"]),
            {"Team A", "Team B", "Draw"}
        )

    def test_sportsdb_duplicate_removal(self):
        raw_matches = deepcopy(self.raw_matches)
        raw_matches.append(deepcopy(raw_matches[0]))

        normalized, cleaning, validation = (
            self._process_matches(raw_matches)
        )

        self.assertEqual(len(normalized), 2)
        self.assertEqual(
            cleaning.stats.exact_duplicates_removed, 1
        )
        self.assertEqual(cleaning.stats.accepted_rows, 1)
        self.assertEqual(validation.stats.accepted_rows, 1)

        self.assertTrue(cleaning.rejected.empty)
        self.assertTrue(validation.rejected.empty)

    def test_sportsdb_missing_critical_values(self):
        raw_matches = deepcopy(self.raw_matches)
        raw_matches[0]["strHomeTeam"] = None

        normalized, cleaning, validation = (
            self._process_matches(raw_matches)
        )

        self.assertEqual(len(normalized), 1)
        self.assertEqual(cleaning.stats.missing_value_rows, 1)
        self.assertEqual(cleaning.stats.rejected_rows, 1)

        self.assertTrue(cleaning.accepted.empty)

        self.assertEqual(
            cleaning.rejected.loc[0, "rejection_reason"],
            "missing_critical_values"
        )

        self.assertEqual(validation.stats.input_rows, 0)
        self.assertTrue(validation.accepted.empty)
        self.assertTrue(validation.rejected.empty)

    def test_sportsdb_semantic_validation(self):
        raw_matches = deepcopy(self.raw_matches)
        raw_matches[0]["intHomeScore"] = "-1"

        normalized, cleaning, validation = (
            self._process_matches(raw_matches)
        )

        self.assertEqual(len(normalized), 1)
        self.assertEqual(cleaning.stats.accepted_rows, 1)
        self.assertEqual(cleaning.stats.rejected_rows, 0)

        self.assertEqual(validation.stats.accepted_rows, 0)
        self.assertEqual(validation.stats.rejected_rows, 1)

        self.assertEqual(
            validation.rejected.loc[0, "validation_reason"],
            "negative_home_score"
        )


    def test_sportsdb_duplicate_removal(self):
        raw_matches = deepcopy(self.raw_matches)
        raw_matches.append(deepcopy(raw_matches[0]))

        normalized, cleaning, validation = (
            self._process_matches(raw_matches)
        )

        self.assertEqual(len(normalized), 2)
        self.assertEqual(
            cleaning.stats.exact_duplicates_removed, 1
        )
        self.assertEqual(cleaning.stats.accepted_rows, 1)
        self.assertEqual(validation.stats.accepted_rows, 1)

        self.assertTrue(cleaning.rejected.empty)
        self.assertTrue(validation.rejected.empty)

    def test_sportsdb_missing_critical_values(self):
        raw_matches = deepcopy(self.raw_matches)
        raw_matches[0]["strHomeTeam"] = None

        normalized, cleaning, validation = (
            self._process_matches(raw_matches)
        )

        self.assertEqual(len(normalized), 1)
        self.assertEqual(cleaning.stats.missing_value_rows, 1)
        self.assertEqual(cleaning.stats.rejected_rows, 1)

        self.assertTrue(cleaning.accepted.empty)

        self.assertEqual(
            cleaning.rejected.loc[0, "rejection_reason"],
            "missing_critical_values"
        )

        self.assertEqual(validation.stats.input_rows, 0)
        self.assertTrue(validation.accepted.empty)
        self.assertTrue(validation.rejected.empty)

    def test_sportsdb_semantic_validation(self):
        raw_matches = deepcopy(self.raw_matches)
        raw_matches[0]["intHomeScore"] = "-1"

        normalized, cleaning, validation = (
            self._process_matches(raw_matches)
        )

        self.assertEqual(len(normalized), 1)
        self.assertEqual(cleaning.stats.accepted_rows, 1)
        self.assertEqual(cleaning.stats.rejected_rows, 0)

        self.assertEqual(validation.stats.accepted_rows, 0)
        self.assertEqual(validation.stats.rejected_rows, 1)

        self.assertEqual(
            validation.rejected.loc[0, "validation_reason"],
            "negative_home_score"
        )


    def test_odds_duplicate_removal(self):
        raw_odds = deepcopy(self.raw_odds)

        outcomes = (
            raw_odds[0]["bookmakers"][0]["markets"][0]["outcomes"]
        )

        outcomes.append(deepcopy(outcomes[0]))

        normalized, cleaning, validation = (
            self._process_odds(raw_odds)
        )

        self.assertEqual(len(normalized), 4)

        self.assertEqual(
            cleaning.stats.exact_duplicates_removed, 1
        )

        self.assertEqual(cleaning.stats.accepted_rows, 3)
        self.assertEqual(validation.stats.accepted_rows, 3)

        self.assertTrue(cleaning.rejected.empty)
        self.assertTrue(validation.rejected.empty)

    def test_odds_invalid_price_market_rejection(self):
        raw_odds = deepcopy(self.raw_odds)

        outcomes = (
            raw_odds[0]["bookmakers"][0]["markets"][0]["outcomes"]
        )

        outcomes[0]["price"] = 0.8

        normalized, cleaning, validation = (
            self._process_odds(raw_odds)
        )

        self.assertEqual(len(normalized), 3)
        self.assertEqual(cleaning.stats.accepted_rows, 3)

        self.assertEqual(validation.stats.accepted_rows, 0)
        self.assertEqual(validation.stats.rejected_rows, 3)
        self.assertEqual(validation.stats.record_failure_rows, 1)
        self.assertEqual(validation.stats.market_failure_rows, 3)

        self.assertEqual(
            validation.rejected.loc[0, "validation_reason"],
            "invalid_price;incomplete_market"
        )

    def test_market_incomplete_after_cleaning(self):
        raw_odds = deepcopy(self.raw_odds)

        outcomes = (
            raw_odds[0]["bookmakers"][0]["markets"][0]["outcomes"]
        )

        outcomes[2]["name"] = None

        normalized, cleaning, validation = (
            self._process_odds(raw_odds)
        )

        self.assertEqual(len(normalized), 3)
        self.assertEqual(cleaning.stats.accepted_rows, 2)
        self.assertEqual(cleaning.stats.rejected_rows, 1)
        self.assertEqual(cleaning.stats.missing_value_rows, 1)

        self.assertEqual(validation.stats.input_rows, 2)
        self.assertEqual(validation.stats.accepted_rows, 0)
        self.assertEqual(validation.stats.rejected_rows, 2)
        self.assertEqual(validation.stats.record_failure_rows, 0)
        self.assertEqual(validation.stats.market_failure_rows, 2)

        self.assertTrue(
            validation.rejected["validation_reason"]
            .eq("incomplete_market").all()
        )


    def test_historical_odds_preservation(self):
        raw_odds = deepcopy(self.raw_odds)
        historical_event = deepcopy(raw_odds[0])

        bookmaker = historical_event["bookmakers"][0]
        bookmaker["last_update"] = "2026-12-10T11:00:00Z"

        market = bookmaker["markets"][0]
        market["last_update"] = "2026-12-10T10:59:00Z"
        market["outcomes"][0]["price"] = 2.2

        raw_odds.append(historical_event)

        normalized, cleaning, validation = (
            self._process_odds(raw_odds)
        )

        self.assertEqual(len(normalized), 6)
        self.assertEqual(cleaning.stats.accepted_rows, 6)

        self.assertEqual(
            cleaning.stats.exact_duplicates_removed, 0
        )

        self.assertEqual(cleaning.stats.conflicting_rows, 0)
        self.assertEqual(validation.stats.accepted_rows, 6)

        self.assertEqual(
            validation.accepted["market_last_update"].nunique(),
            2
        )

        self.assertTrue(validation.rejected.empty)

        assert_frame_equal(
            validation.accepted,
            normalized
        )

    def test_empty_input_pipeline(self):
        for processor in (
            self._process_matches,
            self._process_odds
        ):
            with self.subTest(processor=processor.__name__):
                normalized, cleaning, validation = processor([])

                self.assertTrue(normalized.empty)
                self.assertTrue(cleaning.accepted.empty)
                self.assertTrue(cleaning.rejected.empty)
                self.assertTrue(validation.accepted.empty)
                self.assertTrue(validation.rejected.empty)

                self.assertEqual(cleaning.stats.input_rows, 0)
                self.assertEqual(validation.stats.input_rows, 0)

                assert_frame_equal(
                    validation.accepted,
                    normalized
                )


    def test_full_pipeline_reconciliation(self):
        raw_matches = deepcopy(self.raw_matches)

        duplicate = deepcopy(raw_matches[0])

        missing = deepcopy(raw_matches[0])
        missing["idEvent"] = "TEST_EVENT_002"
        missing["strHomeTeam"] = None

        invalid = deepcopy(raw_matches[0])
        invalid["idEvent"] = "TEST_EVENT_003"
        invalid["intHomeScore"] = "-1"

        raw_matches.extend([duplicate, missing, invalid])

        normalized, cleaning, validation = (
            self._process_matches(raw_matches)
        )

        self.assertEqual(len(normalized), 4)

        self.assertEqual(cleaning.stats.input_rows, 4)
        self.assertEqual(cleaning.stats.accepted_rows, 2)
        self.assertEqual(cleaning.stats.rejected_rows, 1)

        self.assertEqual(
            cleaning.stats.exact_duplicates_removed, 1
        )

        self.assertEqual(validation.stats.input_rows, 2)
        self.assertEqual(validation.stats.accepted_rows, 1)
        self.assertEqual(validation.stats.rejected_rows, 1)

        self.assertEqual(
            cleaning.stats.accepted_rows,
            validation.stats.input_rows
        )

        self.assertEqual(
            len(normalized),
            cleaning.stats.exact_duplicates_removed
            + cleaning.stats.rejected_rows
            + validation.stats.rejected_rows
            + validation.stats.accepted_rows
        )

        self.assertEqual(
            validation.accepted.loc[0, "event_id"],
            "TEST_EVENT_001"
        )

    def test_raw_input_immutability(self):
        for processor, raw_data in (
            (self._process_matches, self.raw_matches),
            (self._process_odds, self.raw_odds)
        ):
            with self.subTest(processor=processor.__name__):
                original = deepcopy(raw_data)

                processor(raw_data)

                self.assertEqual(raw_data, original)


if __name__ == "__main__":
    unittest.main()