
"""Automated unit tests for cross-provider event matching."""

import unittest
from unittest.mock import patch

import pandas as pd
from pandas.testing import assert_frame_equal

from processing.event_matcher import match_events


class TestEventMatcher(unittest.TestCase):
    """Test the cross-provider event matching engine."""

    SPORTSDB_TEST_DTYPES = {
        "event_id": "string",
        "league_id": "string",
        "league_name": "string",
        "home_team": "string",
        "away_team": "string",
        "commence_time": "datetime64[ns, UTC]"
    }

    ODDS_TEST_DTYPES = {
        "event_id": "string",
        "sport_key": "string",
        "home_team": "string",
        "away_team": "string",
        "commence_time": "datetime64[ns, UTC]"
    }

    @staticmethod
    def _sportsdb_event(**overrides) -> dict:
        """Create a synthetic SportsDB event."""

        event = {
            "event_id": "S001",
            "league_id": "4328",
            "league_name": "English Premier League",
            "home_team": "Fulham",
            "away_team": "Brentford",
            "commence_time": "2026-12-12T15:00:00Z"
        }

        event.update(overrides)

        return event

    @staticmethod
    def _odds_event(**overrides) -> dict:
        """Create a synthetic Odds API event."""

        event = {
            "event_id": "O001",
            "sport_key": "soccer_epl",
            "home_team": "Fulham",
            "away_team": "Brentford",
            "commence_time": "2026-12-12T15:00:00Z"
        }

        event.update(overrides)

        return event

    def _make_matches(
        self,
        records: list[dict]
    ) -> pd.DataFrame:
        """Build a typed SportsDB test DataFrame."""

        dataframe = pd.DataFrame(
            records,
            columns=list(self.SPORTSDB_TEST_DTYPES)
        )

        return dataframe.astype(
            self.SPORTSDB_TEST_DTYPES
        )

    def _make_odds(
        self,
        records: list[dict]
    ) -> pd.DataFrame:
        """Build a typed Odds API test DataFrame."""

        dataframe = pd.DataFrame(
            records,
            columns=list(self.ODDS_TEST_DTYPES)
        )

        return dataframe.astype(
            self.ODDS_TEST_DTYPES
        )

    def setUp(self) -> None:
        """Create fresh input fixtures before each test."""

        self.matches = self._make_matches([
            self._sportsdb_event()
        ])

        self.odds = self._make_odds([
            self._odds_event()
        ])

    # Input Contract Validation

    def test_invalid_sportsdb_input_type(self):
        with self.assertRaisesRegex(
            TypeError,
            "SportsDB input must be a pandas DataFrame"
        ):
            match_events([], self.odds)

    def test_invalid_odds_input_type(self):
        with self.assertRaisesRegex(
            TypeError,
            "Odds API input must be a pandas DataFrame"
        ):
            match_events(self.matches, [])

    def test_duplicate_sportsdb_columns(self):
        matches = pd.concat(
            [
                self.matches,
                self.matches[["event_id"]]
            ],
            axis=1
        )

        with self.assertRaisesRegex(
            ValueError,
            "SportsDB input contains duplicate columns"
        ):
            match_events(matches, self.odds)

    def test_duplicate_odds_columns(self):
        odds = pd.concat(
            [
                self.odds,
                self.odds[["event_id"]]
            ],
            axis=1
        )

        with self.assertRaisesRegex(
            ValueError,
            "Odds API input contains duplicate columns"
        ):
            match_events(self.matches, odds)

    def test_missing_sportsdb_column(self):
        matches = self.matches.drop(
            columns=["league_id"]
        )

        with self.assertRaisesRegex(
            ValueError,
            "SportsDB input is missing required columns"
        ):
            match_events(matches, self.odds)

    def test_missing_odds_column(self):
        odds = self.odds.drop(
            columns=["sport_key"]
        )

        with self.assertRaisesRegex(
            ValueError,
            "Odds API input is missing required columns"
        ):
            match_events(self.matches, odds)

    def test_invalid_sportsdb_column_dtype(self):
        matches = self.matches.astype({
            "event_id": "object"
        })

        with self.assertRaisesRegex(
            TypeError,
            "SportsDB column 'event_id' must have"
        ):
            match_events(matches, self.odds)

    def test_invalid_odds_column_dtype(self):
        odds = self.odds.astype({
            "event_id": "object"
        })

        with self.assertRaisesRegex(
            TypeError,
            "Odds API column 'event_id' must have"
        ):
            match_events(self.matches, odds)

    def test_missing_critical_sportsdb_value(self):
        critical_columns = [
            "event_id",
            "league_id",
            "home_team",
            "away_team",
            "commence_time"
        ]

        for column in critical_columns:
            with self.subTest(column=column):
                matches = self._make_matches([
                    self._sportsdb_event(
                        **{column: None}
                    )
                ])

                with self.assertRaisesRegex(
                    ValueError,
                    f"SportsDB column '{column}' "
                    "contains missing values"
                ):
                    match_events(matches, self.odds)

    def test_missing_critical_odds_value(self):
        critical_columns = [
            "event_id",
            "sport_key",
            "home_team",
            "away_team",
            "commence_time"
        ]

        for column in critical_columns:
            with self.subTest(column=column):
                odds = self._make_odds([
                    self._odds_event(
                        **{column: None}
                    )
                ])

                with self.assertRaisesRegex(
                    ValueError,
                    f"Odds API column '{column}' "
                    "contains missing values"
                ):
                    match_events(self.matches, odds)

    def test_blank_critical_sportsdb_value(self):
        critical_columns = [
            "event_id",
            "league_id",
            "home_team",
            "away_team"
        ]

        for column in critical_columns:
            for value in ["", " ", "   "]:
                with self.subTest(
                    column=column,
                    value=value
                ):
                    matches = self._make_matches([
                        self._sportsdb_event(
                            **{column: value}
                        )
                    ])

                    with self.assertRaisesRegex(
                        ValueError,
                        f"SportsDB column '{column}' "
                        "contains blank values"
                    ):
                        match_events(matches, self.odds)

    def test_blank_critical_odds_value(self):
        critical_columns = [
            "event_id",
            "sport_key",
            "home_team",
            "away_team"
        ]

        for column in critical_columns:
            for value in ["", " ", "   "]:
                with self.subTest(
                    column=column,
                    value=value
                ):
                    odds = self._make_odds([
                        self._odds_event(
                            **{column: value}
                        )
                    ])

                    with self.assertRaisesRegex(
                        ValueError,
                        f"Odds API column '{column}' "
                        "contains blank values"
                    ):
                        match_events(self.matches, odds)

    def test_invalid_timestamp_tolerance_type(self):
        invalid_values = [
            None,
            "15",
            15.0,
            True,
            False,
            [],
            {}
        ]

        for value in invalid_values:
            with self.subTest(value=value):
                with self.assertRaisesRegex(
                    TypeError,
                    "timestamp_tolerance_minutes "
                    "must be an integer"
                ):
                    match_events(
                        self.matches,
                        self.odds,
                        timestamp_tolerance_minutes=value
                    )

    def test_negative_timestamp_tolerance(self):
        for value in [-1, -15, -100]:
            with self.subTest(value=value):
                with self.assertRaisesRegex(
                    ValueError,
                    "timestamp_tolerance_minutes "
                    "must be non-negative"
                ):
                    match_events(
                        self.matches,
                        self.odds,
                        timestamp_tolerance_minutes=value
                    )

    # Basic Event Matching

    def test_exact_event_matching(self):
        result = match_events(
            self.matches,
            self.odds
        )

        self.assertEqual(len(result.matched), 1)
        self.assertEqual(result.stats.matched_events, 1)

        matched_event = result.matched.iloc[0]

        self.assertEqual(
            matched_event["matching_method"],
            "exact"
        )

        self.assertEqual(
            matched_event["timestamp_difference_seconds"],
            0.0
        )

        self.assertTrue(result.unmatched_matches.empty)
        self.assertTrue(result.unmatched_odds.empty)
        self.assertTrue(result.ambiguous_matches.empty)
        self.assertTrue(result.ambiguous_odds.empty)
        self.assertTrue(result.inconsistent_matches.empty)
        self.assertTrue(result.inconsistent_odds.empty)

    def test_provider_ids_are_preserved(self):
        result = match_events(
            self.matches,
            self.odds
        )

        matched_event = result.matched.iloc[0]

        self.assertEqual(
            matched_event["sportsdb_event_id"],
            "S001"
        )

        self.assertEqual(
            matched_event["odds_event_id"],
            "O001"
        )

        self.assertEqual(
            matched_event["league_id"],
            "4328"
        )

        self.assertEqual(
            matched_event["sport_key"],
            "soccer_epl"
        )

    def test_original_team_names_are_preserved(self):
        matches = self._make_matches([
            self._sportsdb_event(
                home_team="  FULHAM  ",
                away_team="BRENTFORD"
            )
        ])

        result = match_events(
            matches,
            self.odds
        )

        matched_event = result.matched.iloc[0]

        self.assertEqual(
            matched_event["sportsdb_home_team"],
            "  FULHAM  "
        )

        self.assertEqual(
            matched_event["sportsdb_away_team"],
            "BRENTFORD"
        )

        self.assertEqual(
            matched_event["odds_home_team"],
            "Fulham"
        )

        self.assertEqual(
            matched_event["odds_away_team"],
            "Brentford"
        )

    def test_matched_output_schema(self):
        result = match_events(
            self.matches,
            self.odds
        )

        expected_dtypes = {
            "sportsdb_event_id": "string",
            "odds_event_id": "string",
            "league_id": "string",
            "sport_key": "string",
            "sportsdb_home_team": "string",
            "sportsdb_away_team": "string",
            "odds_home_team": "string",
            "odds_away_team": "string",
            "sportsdb_commence_time": "datetime64[ns, UTC]",
            "odds_commence_time": "datetime64[ns, UTC]",
            "timestamp_difference_seconds": "float64",
            "matching_method": "string"
        }

        self.assertEqual(
            list(result.matched.columns),
            list(expected_dtypes)
        )

        self.assertEqual(
            result.matched.dtypes.astype(str).to_dict(),
            expected_dtypes
        )

    def test_multiple_independent_events(self):
        matches = self._make_matches([
            self._sportsdb_event(),
            self._sportsdb_event(
                event_id="S002",
                home_team="Arsenal",
                away_team="Chelsea"
            )
        ])

        odds = self._make_odds([
            self._odds_event(
                event_id="O002",
                home_team="Arsenal",
                away_team="Chelsea"
            ),
            self._odds_event()
        ])

        result = match_events(matches, odds)

        self.assertEqual(len(result.matched), 2)

        actual_mapping = dict(zip(
            result.matched["sportsdb_event_id"],
            result.matched["odds_event_id"],
            strict=True
        ))

        self.assertEqual(
            actual_mapping,
            {
                "S001": "O001",
                "S002": "O002"
            }
        )

        self.assertEqual(result.stats.matched_events, 2)
        self.assertTrue(result.unmatched_matches.empty)
        self.assertTrue(result.unmatched_odds.empty)

    def test_different_home_team_is_not_matched(self):
        odds = self._make_odds([
            self._odds_event(
                home_team="Arsenal"
            )
        ])

        result = match_events(
            self.matches,
            odds
        )

        self.assertTrue(result.matched.empty)
        self.assertEqual(result.stats.matched_events, 0)
        self.assertEqual(len(result.unmatched_matches), 1)
        self.assertEqual(len(result.unmatched_odds), 1)

    def test_different_away_team_is_not_matched(self):
        odds = self._make_odds([
            self._odds_event(
                away_team="Chelsea"
            )
        ])

        result = match_events(
            self.matches,
            odds
        )

        self.assertTrue(result.matched.empty)
        self.assertEqual(result.stats.matched_events, 0)
        self.assertEqual(len(result.unmatched_matches), 1)
        self.assertEqual(len(result.unmatched_odds), 1)

    def test_reversed_teams_are_not_matched(self):
        odds = self._make_odds([
            self._odds_event(
                home_team="Brentford",
                away_team="Fulham"
            )
        ])

        result = match_events(
            self.matches,
            odds
        )

        self.assertTrue(result.matched.empty)
        self.assertEqual(result.stats.matched_events, 0)

        self.assertEqual(
            result.unmatched_matches.iloc[0]["reason"],
            "no_matching_event"
        )

        self.assertEqual(
            result.unmatched_odds.iloc[0]["reason"],
            "no_matching_event"
        )

    # Timestamp Tolerance

    def test_later_timestamp_within_tolerance(self):
        odds = self._make_odds([
            self._odds_event(
                commence_time="2026-12-12T15:10:00Z"
            )
        ])

        result = match_events(self.matches, odds)

        self.assertEqual(len(result.matched), 1)

        self.assertEqual(
            result.matched.iloc[0][
                "timestamp_difference_seconds"
            ],
            600.0
        )

    def test_earlier_timestamp_within_tolerance(self):
        odds = self._make_odds([
            self._odds_event(
                commence_time="2026-12-12T14:50:00Z"
            )
        ])

        result = match_events(self.matches, odds)

        self.assertEqual(len(result.matched), 1)

        self.assertEqual(
            result.matched.iloc[0][
                "timestamp_difference_seconds"
            ],
            600.0
        )

    def test_positive_timestamp_tolerance_boundary(self):
        odds = self._make_odds([
            self._odds_event(
                commence_time="2026-12-12T15:15:00Z"
            )
        ])

        result = match_events(self.matches, odds)

        self.assertEqual(len(result.matched), 1)

        self.assertEqual(
            result.matched.iloc[0][
                "timestamp_difference_seconds"
            ],
            900.0
        )

    def test_negative_timestamp_tolerance_boundary(self):
        odds = self._make_odds([
            self._odds_event(
                commence_time="2026-12-12T14:45:00Z"
            )
        ])

        result = match_events(self.matches, odds)

        self.assertEqual(len(result.matched), 1)

        self.assertEqual(
            result.matched.iloc[0][
                "timestamp_difference_seconds"
            ],
            900.0
        )

    def test_positive_timestamp_tolerance_exceeded(self):
        odds = self._make_odds([
            self._odds_event(
                commence_time="2026-12-12T15:15:01Z"
            )
        ])

        result = match_events(self.matches, odds)

        self.assertTrue(result.matched.empty)
        self.assertEqual(len(result.unmatched_matches), 1)
        self.assertEqual(len(result.unmatched_odds), 1)

        self.assertEqual(
            result.unmatched_matches.iloc[0]["reason"],
            "no_matching_event"
        )

        self.assertEqual(
            result.unmatched_odds.iloc[0]["reason"],
            "no_matching_event"
        )

    def test_negative_timestamp_tolerance_exceeded(self):
        odds = self._make_odds([
            self._odds_event(
                commence_time="2026-12-12T14:44:59Z"
            )
        ])

        result = match_events(self.matches, odds)

        self.assertTrue(result.matched.empty)
        self.assertEqual(len(result.unmatched_matches), 1)
        self.assertEqual(len(result.unmatched_odds), 1)

    def test_zero_tolerance_with_exact_timestamp(self):
        result = match_events(
            self.matches,
            self.odds,
            timestamp_tolerance_minutes=0
        )

        self.assertEqual(len(result.matched), 1)

        self.assertEqual(
            result.matched.iloc[0][
                "timestamp_difference_seconds"
            ],
            0.0
        )

    def test_zero_tolerance_with_different_timestamp(self):
        odds = self._make_odds([
            self._odds_event(
                commence_time="2026-12-12T15:00:01Z"
            )
        ])

        result = match_events(
            self.matches,
            odds,
            timestamp_tolerance_minutes=0
        )

        self.assertTrue(result.matched.empty)
        self.assertEqual(len(result.unmatched_matches), 1)
        self.assertEqual(len(result.unmatched_odds), 1)

    def test_custom_extended_timestamp_tolerance(self):
        odds = self._make_odds([
            self._odds_event(
                commence_time="2026-12-12T15:20:00Z"
            )
        ])

        result = match_events(
            self.matches,
            odds,
            timestamp_tolerance_minutes=30
        )

        self.assertEqual(len(result.matched), 1)

        self.assertEqual(
            result.matched.iloc[0][
                "timestamp_difference_seconds"
            ],
            1200.0
        )

    def test_custom_reduced_timestamp_tolerance(self):
        odds = self._make_odds([
            self._odds_event(
                commence_time="2026-12-12T15:10:00Z"
            )
        ])

        result = match_events(
            self.matches,
            odds,
            timestamp_tolerance_minutes=5
        )

        self.assertTrue(result.matched.empty)
        self.assertEqual(len(result.unmatched_matches), 1)
        self.assertEqual(len(result.unmatched_odds), 1)

    # League Mapping & Coverage

    def test_all_configured_league_mappings(self):
        expected_mappings = {
            "4328": "soccer_epl",
            "4329": "soccer_efl_champ",
            "4330": "soccer_spl",
            "4331": "soccer_germany_bundesliga",
            "4332": "soccer_italy_serie_a",
            "4334": "soccer_france_ligue_one",
            "4335": "soccer_spain_la_liga",
            "4336": "soccer_greece_super_league",
            "4337": "soccer_netherlands_eredivisie",
            "4338": "soccer_belgium_first_div"
        }

        for league_id, sport_key in expected_mappings.items():
            with self.subTest(
                league_id=league_id,
                sport_key=sport_key
            ):
                matches = self._make_matches([
                    self._sportsdb_event(
                        league_id=league_id,
                        league_name="Synthetic Test League"
                    )
                ])

                odds = self._make_odds([
                    self._odds_event(
                        sport_key=sport_key
                    )
                ])

                result = match_events(matches, odds)

                self.assertEqual(len(result.matched), 1)

                self.assertEqual(
                    result.matched.iloc[0]["league_id"],
                    league_id
                )

                self.assertEqual(
                    result.matched.iloc[0]["sport_key"],
                    sport_key
                )

    def test_cross_league_matching_is_prevented(self):
        matches = self._make_matches([
            self._sportsdb_event()
        ])

        odds = self._make_odds([
            self._odds_event(
                sport_key="soccer_efl_champ"
            ),
            self._odds_event(
                event_id="O002",
                home_team="Arsenal",
                away_team="Chelsea"
            )
        ])

        result = match_events(matches, odds)

        self.assertTrue(result.matched.empty)
        self.assertEqual(len(result.unmatched_matches), 1)
        self.assertEqual(len(result.unmatched_odds), 2)

        self.assertEqual(
            result.unmatched_matches.iloc[0]["reason"],
            "no_matching_event"
        )

    def test_unsupported_sportsdb_league(self):
        matches = self._make_matches([
            self._sportsdb_event(
                league_id="999999",
                league_name="Unsupported Test League"
            )
        ])

        result = match_events(matches, self.odds)

        self.assertTrue(result.matched.empty)
        self.assertEqual(len(result.unmatched_matches), 1)

        self.assertEqual(
            result.unmatched_matches.iloc[0]["reason"],
            "unsupported_league"
        )

    def test_missing_odds_league_coverage(self):
        odds = self._make_odds([
            self._odds_event(
                sport_key="soccer_efl_champ"
            )
        ])

        result = match_events(self.matches, odds)

        self.assertTrue(result.matched.empty)
        self.assertEqual(len(result.unmatched_matches), 1)

        self.assertEqual(
            result.unmatched_matches.iloc[0]["reason"],
            "no_league_coverage"
        )

    def test_missing_sportsdb_league_coverage(self):
        matches = self._make_matches([
            self._sportsdb_event(
                league_id="4331",
                league_name="German Bundesliga"
            )
        ])

        result = match_events(matches, self.odds)

        self.assertTrue(result.matched.empty)
        self.assertEqual(len(result.unmatched_odds), 1)

        self.assertEqual(
            result.unmatched_odds.iloc[0]["reason"],
            "no_league_coverage"
        )

    def test_available_league_without_matching_event(self):
        odds = self._make_odds([
            self._odds_event(
                home_team="Arsenal",
                away_team="Chelsea"
            )
        ])

        result = match_events(self.matches, odds)

        self.assertTrue(result.matched.empty)
        self.assertEqual(len(result.unmatched_matches), 1)
        self.assertEqual(len(result.unmatched_odds), 1)

        self.assertEqual(
            result.unmatched_matches.iloc[0]["reason"],
            "no_matching_event"
        )

        self.assertEqual(
            result.unmatched_odds.iloc[0]["reason"],
            "no_matching_event"
        )

    # Team Normalization & Aliases

    def test_case_insensitive_team_matching(self):
        matches = self._make_matches([
            self._sportsdb_event(
                home_team="FULHAM",
                away_team="BRENTFORD"
            )
        ])

        result = match_events(matches, self.odds)

        self.assertEqual(len(result.matched), 1)

        self.assertEqual(
            result.matched.iloc[0]["matching_method"],
            "normalized"
        )

    def test_whitespace_normalized_team_matching(self):
        matches = self._make_matches([
            self._sportsdb_event(
                home_team="  Manchester   United  "
            )
        ])

        odds = self._make_odds([
            self._odds_event(
                home_team="Manchester United"
            )
        ])

        result = match_events(matches, odds)

        self.assertEqual(len(result.matched), 1)

        self.assertEqual(
            result.matched.iloc[0]["matching_method"],
            "normalized"
        )

        self.assertEqual(
            result.matched.iloc[0]["sportsdb_home_team"],
            "  Manchester   United  "
        )

    def test_unicode_normalized_team_matching(self):
        matches = self._make_matches([
            self._sportsdb_event(
                home_team="Bayern Mu\u0308nchen",
                away_team="Borussia Dortmund"
            )
        ])

        odds = self._make_odds([
            self._odds_event(
                home_team="Bayern München",
                away_team="Borussia Dortmund"
            )
        ])

        result = match_events(matches, odds)

        self.assertEqual(len(result.matched), 1)

        self.assertEqual(
            result.matched.iloc[0]["matching_method"],
            "normalized"
        )

    def test_configured_team_alias_matching(self):
        matches = self._make_matches([
            self._sportsdb_event(
                home_team="Man United"
            )
        ])

        odds = self._make_odds([
            self._odds_event(
                home_team="Manchester United"
            )
        ])

        aliases = {
            "man united": "manchester united"
        }

        with patch(
            "processing.team_normalizer.TEAM_ALIASES",
            aliases
        ):
            result = match_events(matches, odds)

        self.assertEqual(len(result.matched), 1)

        self.assertEqual(
            result.matched.iloc[0]["matching_method"],
            "alias"
        )

        self.assertEqual(
            result.matched.iloc[0]["sportsdb_home_team"],
            "Man United"
        )

        self.assertEqual(
            result.matched.iloc[0]["odds_home_team"],
            "Manchester United"
        )

    def test_missing_team_alias_prevents_matching(self):
        matches = self._make_matches([
            self._sportsdb_event(
                home_team="Man United"
            )
        ])

        odds = self._make_odds([
            self._odds_event(
                home_team="Manchester United"
            )
        ])

        with patch(
            "processing.team_normalizer.TEAM_ALIASES",
            {}
        ):
            result = match_events(matches, odds)

        self.assertTrue(result.matched.empty)
        self.assertEqual(len(result.unmatched_matches), 1)
        self.assertEqual(len(result.unmatched_odds), 1)

        self.assertEqual(
            result.unmatched_matches.iloc[0]["reason"],
            "no_matching_event"
        )

    def test_exact_matching_with_active_aliases(self):
        aliases = {
            "fulham": "fulham fc",
            "brentford": "brentford fc"
        }

        with patch(
            "processing.team_normalizer.TEAM_ALIASES",
            aliases
        ):
            result = match_events(
                self.matches,
                self.odds
            )

        self.assertEqual(len(result.matched), 1)

        self.assertEqual(
            result.matched.iloc[0]["matching_method"],
            "exact"
        )

        self.assertEqual(
            result.matched.iloc[0]["sportsdb_home_team"],
            "Fulham"
        )

        self.assertEqual(
            result.matched.iloc[0]["odds_home_team"],
            "Fulham"
        )

    # Ambiguity Resolution

    def test_one_to_many_candidates_are_ambiguous(self):
        odds = self._make_odds([
            self._odds_event(event_id="O001"),
            self._odds_event(event_id="O002")
        ])

        result = match_events(self.matches, odds)

        self.assertTrue(result.matched.empty)

        self.assertEqual(
            set(result.ambiguous_matches["event_id"]),
            {"S001"}
        )

        self.assertEqual(
            set(result.ambiguous_odds["event_id"]),
            {"O001", "O002"}
        )

        self.assertEqual(
            set(result.ambiguous_matches["reason"]),
            {"multiple_candidates"}
        )

        self.assertEqual(
            set(result.ambiguous_odds["reason"]),
            {"multiple_candidates"}
        )

        self.assertTrue(result.unmatched_matches.empty)
        self.assertTrue(result.unmatched_odds.empty)

        self.assertEqual(
            result.stats.ambiguous_sportsdb_events,
            1
        )

        self.assertEqual(
            result.stats.ambiguous_odds_events,
            2
        )

    def test_many_to_one_candidates_are_ambiguous(self):
        matches = self._make_matches([
            self._sportsdb_event(event_id="S001"),
            self._sportsdb_event(event_id="S002")
        ])

        result = match_events(matches, self.odds)

        self.assertTrue(result.matched.empty)

        self.assertEqual(
            set(result.ambiguous_matches["event_id"]),
            {"S001", "S002"}
        )

        self.assertEqual(
            set(result.ambiguous_odds["event_id"]),
            {"O001"}
        )

        self.assertTrue(result.unmatched_matches.empty)
        self.assertTrue(result.unmatched_odds.empty)

        self.assertEqual(
            result.stats.ambiguous_sportsdb_events,
            2
        )

        self.assertEqual(
            result.stats.ambiguous_odds_events,
            1
        )

    def test_many_to_many_candidates_are_ambiguous(self):
        matches = self._make_matches([
            self._sportsdb_event(event_id="S001"),
            self._sportsdb_event(event_id="S002")
        ])

        odds = self._make_odds([
            self._odds_event(event_id="O001"),
            self._odds_event(event_id="O002")
        ])

        result = match_events(matches, odds)

        self.assertTrue(result.matched.empty)

        self.assertEqual(
            set(result.ambiguous_matches["event_id"]),
            {"S001", "S002"}
        )

        self.assertEqual(
            set(result.ambiguous_odds["event_id"]),
            {"O001", "O002"}
        )

        self.assertEqual(
            len(result.ambiguous_matches),
            2
        )

        self.assertEqual(
            len(result.ambiguous_odds),
            2
        )

        self.assertTrue(result.unmatched_matches.empty)
        self.assertTrue(result.unmatched_odds.empty)

    def test_independent_valid_pair_is_preserved(self):
        matches = self._make_matches([
            self._sportsdb_event(),
            self._sportsdb_event(
                event_id="S002",
                home_team="Arsenal",
                away_team="Chelsea"
            )
        ])

        odds = self._make_odds([
            self._odds_event(),
            self._odds_event(event_id="O002"),
            self._odds_event(
                event_id="O003",
                home_team="Arsenal",
                away_team="Chelsea"
            )
        ])

        result = match_events(matches, odds)

        self.assertEqual(len(result.matched), 1)

        self.assertEqual(
            result.matched.iloc[0]["sportsdb_event_id"],
            "S002"
        )

        self.assertEqual(
            result.matched.iloc[0]["odds_event_id"],
            "O003"
        )

        self.assertEqual(
            set(result.ambiguous_matches["event_id"]),
            {"S001"}
        )

        self.assertEqual(
            set(result.ambiguous_odds["event_id"]),
            {"O001", "O002"}
        )

        self.assertTrue(result.unmatched_matches.empty)
        self.assertTrue(result.unmatched_odds.empty)

    def test_closest_timestamp_is_not_selected(self):
        odds = self._make_odds([
            self._odds_event(
                event_id="O001",
                commence_time="2026-12-12T15:00:00Z"
            ),
            self._odds_event(
                event_id="O002",
                commence_time="2026-12-12T15:10:00Z"
            )
        ])

        result = match_events(self.matches, odds)

        self.assertTrue(result.matched.empty)

        self.assertEqual(
            set(result.ambiguous_matches["event_id"]),
            {"S001"}
        )

        self.assertEqual(
            set(result.ambiguous_odds["event_id"]),
            {"O001", "O002"}
        )

    def test_partial_candidate_graph_remains_ambiguous(self):
        matches = self._make_matches([
            self._sportsdb_event(
                event_id="S001",
                commence_time="2026-12-12T15:00:00Z"
            ),
            self._sportsdb_event(
                event_id="S002",
                commence_time="2026-12-12T15:20:00Z"
            )
        ])

        odds = self._make_odds([
            self._odds_event(
                event_id="O001",
                commence_time="2026-12-12T15:00:00Z"
            ),
            self._odds_event(
                event_id="O002",
                commence_time="2026-12-12T15:10:00Z"
            )
        ])

        result = match_events(matches, odds)

        self.assertTrue(result.matched.empty)

        self.assertEqual(
            set(result.ambiguous_matches["event_id"]),
            {"S001", "S002"}
        )

        self.assertEqual(
            set(result.ambiguous_odds["event_id"]),
            {"O001", "O002"}
        )

        self.assertEqual(
            set(result.ambiguous_matches["reason"]),
            {"multiple_candidates"}
        )

        self.assertEqual(
            set(result.ambiguous_odds["reason"]),
            {"multiple_candidates"}
        )

        self.assertTrue(result.unmatched_matches.empty)
        self.assertTrue(result.unmatched_odds.empty)

    # Inconsistent Event Handling

    def test_inconsistent_sportsdb_event(self):
        matches = self._make_matches([
            self._sportsdb_event(),
            self._sportsdb_event(
                away_team="Chelsea"
            )
        ])

        result = match_events(matches, self.odds)

        self.assertTrue(result.matched.empty)

        self.assertEqual(
            len(result.inconsistent_matches),
            2
        )

        self.assertEqual(
            set(result.inconsistent_matches["event_id"]),
            {"S001"}
        )

        self.assertEqual(
            set(result.inconsistent_matches["reason"]),
            {"inconsistent_event_metadata"}
        )

        self.assertEqual(
            result.stats.inconsistent_sportsdb_events,
            1
        )

        self.assertTrue(result.ambiguous_matches.empty)
        self.assertTrue(result.unmatched_matches.empty)

        self.assertEqual(
            set(result.ambiguous_odds["event_id"]),
            {"O001"}
        )

        self.assertEqual(
            set(result.ambiguous_odds["reason"]),
            {"inconsistent_candidate_conflict"}
        )

    def test_inconsistent_odds_event(self):
        odds = self._make_odds([
            self._odds_event(),
            self._odds_event(
                commence_time="2026-12-12T16:00:00Z"
            )
        ])

        result = match_events(self.matches, odds)

        self.assertTrue(result.matched.empty)

        self.assertEqual(
            len(result.inconsistent_odds),
            2
        )

        self.assertEqual(
            set(result.inconsistent_odds["event_id"]),
            {"O001"}
        )

        self.assertEqual(
            set(result.inconsistent_odds["reason"]),
            {"inconsistent_event_metadata"}
        )

        self.assertEqual(
            result.stats.inconsistent_odds_events,
            1
        )

        self.assertTrue(result.ambiguous_odds.empty)
        self.assertTrue(result.unmatched_odds.empty)

        self.assertEqual(
            set(result.ambiguous_matches["event_id"]),
            {"S001"}
        )

        self.assertEqual(
            set(result.ambiguous_matches["reason"]),
            {"inconsistent_candidate_conflict"}
        )

    def test_inconsistent_odds_event_blocks_valid_pair(self):
        odds = self._make_odds([
            self._odds_event(event_id="O001"),
            self._odds_event(event_id="O002"),
            self._odds_event(
                event_id="O002",
                away_team="Chelsea"
            )
        ])

        result = match_events(self.matches, odds)

        self.assertTrue(result.matched.empty)

        self.assertEqual(
            set(result.inconsistent_odds["event_id"]),
            {"O002"}
        )

        self.assertEqual(
            set(result.ambiguous_matches["event_id"]),
            {"S001"}
        )

        self.assertEqual(
            set(result.ambiguous_odds["event_id"]),
            {"O001"}
        )

        self.assertEqual(
            set(result.ambiguous_matches["reason"]),
            {"inconsistent_candidate_conflict"}
        )

        self.assertEqual(
            set(result.ambiguous_odds["reason"]),
            {"inconsistent_candidate_conflict"}
        )

        self.assertTrue(result.unmatched_matches.empty)
        self.assertTrue(result.unmatched_odds.empty)

    def test_inconsistent_sportsdb_event_blocks_valid_pair(self):
        matches = self._make_matches([
            self._sportsdb_event(event_id="S001"),
            self._sportsdb_event(event_id="S002"),
            self._sportsdb_event(
                event_id="S002",
                away_team="Chelsea"
            )
        ])

        result = match_events(matches, self.odds)

        self.assertTrue(result.matched.empty)

        self.assertEqual(
            set(result.inconsistent_matches["event_id"]),
            {"S002"}
        )

        self.assertEqual(
            set(result.ambiguous_matches["event_id"]),
            {"S001"}
        )

        self.assertEqual(
            set(result.ambiguous_odds["event_id"]),
            {"O001"}
        )

        self.assertEqual(
            set(result.ambiguous_matches["reason"]),
            {"inconsistent_candidate_conflict"}
        )

        self.assertEqual(
            set(result.ambiguous_odds["reason"]),
            {"inconsistent_candidate_conflict"}
        )

        self.assertTrue(result.unmatched_matches.empty)
        self.assertTrue(result.unmatched_odds.empty)

    def test_unrelated_inconsistent_event_preserves_valid_pair(self):
        odds = self._make_odds([
            self._odds_event(),
            self._odds_event(
                event_id="O002",
                home_team="Arsenal",
                away_team="Chelsea"
            ),
            self._odds_event(
                event_id="O002",
                home_team="Arsenal",
                away_team="Liverpool"
            )
        ])

        result = match_events(self.matches, odds)

        self.assertEqual(len(result.matched), 1)

        self.assertEqual(
            result.matched.iloc[0]["odds_event_id"],
            "O001"
        )

        self.assertEqual(
            set(result.inconsistent_odds["event_id"]),
            {"O002"}
        )

        self.assertTrue(result.ambiguous_matches.empty)
        self.assertTrue(result.ambiguous_odds.empty)

        self.assertEqual(result.stats.matched_events, 1)
        self.assertEqual(
            result.stats.inconsistent_odds_events,
            1
        )

    def test_inconsistent_event_outside_tolerance_preserves_pair(self):
        odds = self._make_odds([
            self._odds_event(),
            self._odds_event(
                event_id="O002",
                commence_time="2026-12-12T16:00:00Z"
            ),
            self._odds_event(
                event_id="O002",
                commence_time="2026-12-12T17:00:00Z"
            )
        ])

        result = match_events(self.matches, odds)

        self.assertEqual(len(result.matched), 1)

        self.assertEqual(
            result.matched.iloc[0]["odds_event_id"],
            "O001"
        )

        self.assertEqual(
            set(result.inconsistent_odds["event_id"]),
            {"O002"}
        )

        self.assertTrue(result.ambiguous_matches.empty)
        self.assertTrue(result.ambiguous_odds.empty)

    def test_combined_ambiguity_and_inconsistent_conflict(self):
        odds = self._make_odds([
            self._odds_event(event_id="O001"),
            self._odds_event(event_id="O002"),
            self._odds_event(event_id="O003"),
            self._odds_event(
                event_id="O003",
                away_team="Chelsea"
            )
        ])

        result = match_events(self.matches, odds)

        self.assertTrue(result.matched.empty)

        self.assertEqual(
            set(result.ambiguous_matches["event_id"]),
            {"S001"}
        )

        self.assertEqual(
            result.ambiguous_matches.iloc[0]["reason"],
            "multiple_candidates;"
            "inconsistent_candidate_conflict"
        )

        self.assertEqual(
            set(result.ambiguous_odds["event_id"]),
            {"O001", "O002"}
        )

        self.assertEqual(
            set(result.ambiguous_odds["reason"]),
            {"multiple_candidates"}
        )

        self.assertEqual(
            set(result.inconsistent_odds["event_id"]),
            {"O003"}
        )

        self.assertTrue(result.unmatched_matches.empty)
        self.assertTrue(result.unmatched_odds.empty)

    def test_league_coverage_includes_inconsistent_events(self):
        inconsistent_odds = self._make_odds([
            self._odds_event(
                home_team="Arsenal",
                away_team="Chelsea"
            ),
            self._odds_event(
                home_team="Arsenal",
                away_team="Liverpool"
            )
        ])

        inconsistent_matches = self._make_matches([
            self._sportsdb_event(
                home_team="Arsenal",
                away_team="Chelsea"
            ),
            self._sportsdb_event(
                home_team="Arsenal",
                away_team="Liverpool"
            )
        ])

        with self.subTest(source="Odds API"):
            result = match_events(
                self.matches,
                inconsistent_odds
            )

            self.assertTrue(result.matched.empty)
            self.assertTrue(result.ambiguous_matches.empty)

            self.assertEqual(
                result.unmatched_matches.iloc[0]["reason"],
                "no_matching_event"
            )

            self.assertEqual(
                result.stats.inconsistent_odds_events,
                1
            )

        with self.subTest(source="SportsDB"):
            result = match_events(
                inconsistent_matches,
                self.odds
            )

            self.assertTrue(result.matched.empty)
            self.assertTrue(result.ambiguous_odds.empty)

            self.assertEqual(
                result.unmatched_odds.iloc[0]["reason"],
                "no_matching_event"
            )

            self.assertEqual(
                result.stats.inconsistent_sportsdb_events,
                1
            )

    # Diagnostics & Statistics

    def _make_mixed_dataset(self):
        """Create a dataset containing all result categories."""
        matches = self._make_matches([
            self._sportsdb_event(
                event_id="S001"
            ),
            self._sportsdb_event(
                event_id="S002",
                home_team="Arsenal",
                away_team="Chelsea"
            ),
            self._sportsdb_event(
                event_id="S003",
                home_team="Liverpool",
                away_team="Everton"
            ),
            self._sportsdb_event(
                event_id="S004",
                home_team="Newcastle",
                away_team="Brighton"
            ),
            self._sportsdb_event(
                event_id="S004",
                home_team="Newcastle",
                away_team="West Ham"
            )
        ])

        odds = self._make_odds([
            self._odds_event(
                event_id="O001"
            ),
            self._odds_event(
                event_id="O002",
                home_team="Tottenham",
                away_team="Crystal Palace"
            ),
            self._odds_event(
                event_id="O003",
                home_team="Liverpool",
                away_team="Everton"
            ),
            self._odds_event(
                event_id="O004",
                home_team="Liverpool",
                away_team="Everton"
            ),
            self._odds_event(
                event_id="O005",
                home_team="Aston Villa",
                away_team="Wolves"
            ),
            self._odds_event(
                event_id="O005",
                home_team="Aston Villa",
                away_team="Burnley"
            )
        ])

        return matches, odds

    def test_sportsdb_diagnostic_schemas(self):
        matches, odds = self._make_mixed_dataset()

        result = match_events(matches, odds)

        expected_dtypes = {
            "event_id": "string",
            "league_id": "string",
            "league_name": "string",
            "home_team": "string",
            "away_team": "string",
            "commence_time": "datetime64[ns, UTC]",
            "reason": "string"
        }

        diagnostic_frames = {
            "unmatched": result.unmatched_matches,
            "ambiguous": result.ambiguous_matches,
            "inconsistent": result.inconsistent_matches
        }

        for category, dataframe in diagnostic_frames.items():
            with self.subTest(category=category):
                self.assertFalse(dataframe.empty)

                self.assertEqual(
                    list(dataframe.columns),
                    list(expected_dtypes)
                )

                self.assertEqual(
                    dataframe.dtypes.astype(str).to_dict(),
                    expected_dtypes
                )

                self.assertTrue(
                    dataframe["reason"].notna().all()
                )

                self.assertTrue(
                    dataframe["reason"].str.strip().ne("").all()
                )

    def test_odds_diagnostic_schemas(self):
        matches, odds = self._make_mixed_dataset()

        result = match_events(matches, odds)

        expected_dtypes = {
            "event_id": "string",
            "sport_key": "string",
            "home_team": "string",
            "away_team": "string",
            "commence_time": "datetime64[ns, UTC]",
            "reason": "string"
        }

        diagnostic_frames = {
            "unmatched": result.unmatched_odds,
            "ambiguous": result.ambiguous_odds,
            "inconsistent": result.inconsistent_odds
        }

        for category, dataframe in diagnostic_frames.items():
            with self.subTest(category=category):
                self.assertFalse(dataframe.empty)

                self.assertEqual(
                    list(dataframe.columns),
                    list(expected_dtypes)
                )

                self.assertEqual(
                    dataframe.dtypes.astype(str).to_dict(),
                    expected_dtypes
                )

                self.assertTrue(
                    dataframe["reason"].notna().all()
                )

                self.assertTrue(
                    dataframe["reason"].str.strip().ne("").all()
                )

    def test_statistics_for_matched_events(self):
        result = match_events(
            self.matches,
            self.odds
        )

        stats = result.stats

        self.assertEqual(stats.sportsdb_events, 1)
        self.assertEqual(stats.odds_events, 1)
        self.assertEqual(stats.matched_events, 1)

        self.assertEqual(stats.unmatched_sportsdb_events, 0)
        self.assertEqual(stats.unmatched_odds_events, 0)

        self.assertEqual(stats.ambiguous_sportsdb_events, 0)
        self.assertEqual(stats.ambiguous_odds_events, 0)

        self.assertEqual(stats.inconsistent_sportsdb_events, 0)
        self.assertEqual(stats.inconsistent_odds_events, 0)

    def test_statistics_for_mixed_results(self):
        matches, odds = self._make_mixed_dataset()

        result = match_events(matches, odds)

        stats = result.stats

        self.assertEqual(len(matches), 5)
        self.assertEqual(len(odds), 6)

        self.assertEqual(stats.sportsdb_events, 4)
        self.assertEqual(stats.odds_events, 5)

        self.assertEqual(stats.matched_events, 1)

        self.assertEqual(stats.unmatched_sportsdb_events, 1)
        self.assertEqual(stats.unmatched_odds_events, 1)

        self.assertEqual(stats.ambiguous_sportsdb_events, 1)
        self.assertEqual(stats.ambiguous_odds_events, 2)

        self.assertEqual(stats.inconsistent_sportsdb_events, 1)
        self.assertEqual(stats.inconsistent_odds_events, 1)

        self.assertEqual(len(result.inconsistent_matches), 2)
        self.assertEqual(len(result.inconsistent_odds), 2)

    def test_complete_event_reconciliation(self):
        matches, odds = self._make_mixed_dataset()

        result = match_events(matches, odds)

        sportsdb_output_ids = (
            set(result.matched["sportsdb_event_id"])
            | set(result.unmatched_matches["event_id"])
            | set(result.ambiguous_matches["event_id"])
            | set(result.inconsistent_matches["event_id"])
        )

        odds_output_ids = (
            set(result.matched["odds_event_id"])
            | set(result.unmatched_odds["event_id"])
            | set(result.ambiguous_odds["event_id"])
            | set(result.inconsistent_odds["event_id"])
        )

        self.assertEqual(
            sportsdb_output_ids,
            set(matches["event_id"])
        )

        self.assertEqual(
            odds_output_ids,
            set(odds["event_id"])
        )

        stats = result.stats

        self.assertEqual(
            stats.sportsdb_events,
            stats.matched_events
            + stats.unmatched_sportsdb_events
            + stats.ambiguous_sportsdb_events
            + stats.inconsistent_sportsdb_events
        )

        self.assertEqual(
            stats.odds_events,
            stats.matched_events
            + stats.unmatched_odds_events
            + stats.ambiguous_odds_events
            + stats.inconsistent_odds_events
        )

    def test_result_classifications_are_mutually_exclusive(self):
        matches, odds = self._make_mixed_dataset()

        result = match_events(matches, odds)

        provider_categories = {
            "SportsDB": [
                set(result.matched["sportsdb_event_id"]),
                set(result.unmatched_matches["event_id"]),
                set(result.ambiguous_matches["event_id"]),
                set(result.inconsistent_matches["event_id"])
            ],
            "Odds API": [
                set(result.matched["odds_event_id"]),
                set(result.unmatched_odds["event_id"]),
                set(result.ambiguous_odds["event_id"]),
                set(result.inconsistent_odds["event_id"])
            ]
        }

        for provider, categories in provider_categories.items():
            with self.subTest(provider=provider):
                total_category_ids = sum(
                    len(category)
                    for category in categories
                )

                unique_category_ids = set().union(
                    *categories
                )

                self.assertEqual(
                    total_category_ids,
                    len(unique_category_ids)
                )

    # Data Integrity & Edge Cases

    def test_both_datasets_empty(self):
        matches = self._make_matches([])
        odds = self._make_odds([])

        result = match_events(matches, odds)

        result_frames = [
            result.matched,
            result.unmatched_matches,
            result.unmatched_odds,
            result.ambiguous_matches,
            result.ambiguous_odds,
            result.inconsistent_matches,
            result.inconsistent_odds
        ]

        for dataframe in result_frames:
            self.assertTrue(dataframe.empty)

        reference = match_events(
            self.matches,
            self.odds
        )

        self.assertEqual(
            result.matched.dtypes.astype(str).to_dict(),
            reference.matched.dtypes.astype(str).to_dict()
        )

        expected_sportsdb_dtypes = {
            **self.SPORTSDB_TEST_DTYPES,
            "reason": "string"
        }

        expected_odds_dtypes = {
            **self.ODDS_TEST_DTYPES,
            "reason": "string"
        }

        for dataframe in [
            result.unmatched_matches,
            result.ambiguous_matches,
            result.inconsistent_matches
        ]:
            self.assertEqual(
                list(dataframe.columns),
                list(expected_sportsdb_dtypes)
            )

            self.assertEqual(
                dataframe.dtypes.astype(str).to_dict(),
                expected_sportsdb_dtypes
            )

        for dataframe in [
            result.unmatched_odds,
            result.ambiguous_odds,
            result.inconsistent_odds
        ]:
            self.assertEqual(
                list(dataframe.columns),
                list(expected_odds_dtypes)
            )

            self.assertEqual(
                dataframe.dtypes.astype(str).to_dict(),
                expected_odds_dtypes
            )

        self.assertTrue(
            all(
                value == 0
                for value in vars(result.stats).values()
            )
        )

    def test_empty_sportsdb_dataset(self):
        matches = self._make_matches([])

        result = match_events(matches, self.odds)

        self.assertTrue(result.matched.empty)
        self.assertTrue(result.unmatched_matches.empty)

        self.assertEqual(
            set(result.unmatched_odds["event_id"]),
            {"O001"}
        )

        self.assertEqual(
            set(result.unmatched_odds["reason"]),
            {"no_league_coverage"}
        )

        self.assertTrue(result.ambiguous_odds.empty)
        self.assertTrue(result.inconsistent_odds.empty)

        self.assertEqual(result.stats.sportsdb_events, 0)
        self.assertEqual(result.stats.odds_events, 1)
        self.assertEqual(result.stats.unmatched_odds_events, 1)

    def test_empty_odds_dataset(self):
        odds = self._make_odds([])

        result = match_events(self.matches, odds)

        self.assertTrue(result.matched.empty)
        self.assertTrue(result.unmatched_odds.empty)

        self.assertEqual(
            set(result.unmatched_matches["event_id"]),
            {"S001"}
        )

        self.assertEqual(
            set(result.unmatched_matches["reason"]),
            {"no_league_coverage"}
        )

        self.assertTrue(result.ambiguous_matches.empty)
        self.assertTrue(result.inconsistent_matches.empty)

        self.assertEqual(result.stats.sportsdb_events, 1)
        self.assertEqual(result.stats.odds_events, 0)
        self.assertEqual(
            result.stats.unmatched_sportsdb_events,
            1
        )

    def test_identical_sportsdb_records_are_collapsed(self):
        matches = self._make_matches([
            self._sportsdb_event(),
            self._sportsdb_event(),
            self._sportsdb_event()
        ])

        result = match_events(matches, self.odds)

        self.assertEqual(len(matches), 3)
        self.assertEqual(len(result.matched), 1)

        self.assertEqual(result.stats.sportsdb_events, 1)
        self.assertEqual(result.stats.matched_events, 1)

        self.assertTrue(result.inconsistent_matches.empty)
        self.assertTrue(result.ambiguous_matches.empty)
        self.assertTrue(result.unmatched_matches.empty)

    def test_multiple_bookmakers_and_historical_odds(self):
        odds = self._make_odds([
            self._odds_event()
            for _ in range(4)
        ])

        odds["bookmaker_key"] = pd.Series(
            ["bookmaker_a", "bookmaker_a",
             "bookmaker_b", "bookmaker_b"],
            dtype="string"
        )

        odds["market_last_update"] = pd.to_datetime([
            "2026-12-12T12:00:00Z",
            "2026-12-12T13:00:00Z",
            "2026-12-12T12:00:00Z",
            "2026-12-12T13:00:00Z"
        ], utc=True).astype("datetime64[ns, UTC]")

        odds["price"] = pd.Series(
            [1.80, 1.85, 1.82, 1.87],
            dtype="float64"
        )

        original_odds = odds.copy(deep=True)

        result = match_events(self.matches, odds)

        self.assertEqual(len(result.matched), 1)
        self.assertEqual(result.stats.odds_events, 1)
        self.assertEqual(result.stats.matched_events, 1)

        self.assertTrue(result.ambiguous_odds.empty)
        self.assertTrue(result.inconsistent_odds.empty)
        self.assertTrue(result.unmatched_odds.empty)

        assert_frame_equal(odds, original_odds)

        enriched_odds = odds.merge(
            result.matched[
                ["odds_event_id", "sportsdb_event_id"]
            ],
            left_on="event_id",
            right_on="odds_event_id",
            how="left",
            validate="many_to_one"
        )

        self.assertEqual(len(enriched_odds), 4)

        self.assertEqual(
            set(enriched_odds["sportsdb_event_id"]),
            {"S001"}
        )

        assert_frame_equal(
            enriched_odds[original_odds.columns],
            original_odds
        )

    def test_input_dataframes_are_not_modified(self):
        matches, odds = self._make_mixed_dataset()

        original_matches = matches.copy(deep=True)
        original_odds = odds.copy(deep=True)

        match_events(matches, odds)

        assert_frame_equal(matches, original_matches)
        assert_frame_equal(odds, original_odds)

    def test_matching_is_deterministic(self):
        matches, odds = self._make_mixed_dataset()

        first = match_events(matches, odds)
        second = match_events(matches, odds)

        shuffled_matches = matches.sample(
            frac=1,
            random_state=42
        ).reset_index(drop=True)

        shuffled_odds = odds.sample(
            frac=1,
            random_state=42
        ).reset_index(drop=True)

        shuffled = match_events(
            shuffled_matches,
            shuffled_odds
        )

        frame_names = [
            "matched",
            "unmatched_matches",
            "unmatched_odds",
            "ambiguous_matches",
            "ambiguous_odds",
            "inconsistent_matches",
            "inconsistent_odds"
        ]

        for name in frame_names:
            with self.subTest(dataframe=name):
                first_frame = getattr(first, name)
                second_frame = getattr(second, name)
                shuffled_frame = getattr(shuffled, name)

                assert_frame_equal(
                    first_frame,
                    second_frame
                )

                sort_columns = list(first_frame.columns)

                assert_frame_equal(
                    first_frame.sort_values(
                        sort_columns
                    ).reset_index(drop=True),
                    shuffled_frame.sort_values(
                        sort_columns
                    ).reset_index(drop=True)
                )

        self.assertEqual(first.stats, second.stats)
        self.assertEqual(first.stats, shuffled.stats)

    def test_output_event_ids_are_unique(self):
        matches, odds = self._make_mixed_dataset()

        matches = pd.concat(
            [matches, matches],
            ignore_index=True
        )

        odds = pd.concat(
            [odds, odds],
            ignore_index=True
        )

        result = match_events(matches, odds)

        self.assertTrue(
            result.matched["sportsdb_event_id"].is_unique
        )

        self.assertTrue(
            result.matched["odds_event_id"].is_unique
        )

        for dataframe in [
            result.unmatched_matches,
            result.unmatched_odds,
            result.ambiguous_matches,
            result.ambiguous_odds
        ]:
            self.assertTrue(
                dataframe["event_id"].is_unique
            )

        for dataframe in [
            result.inconsistent_matches,
            result.inconsistent_odds
        ]:
            self.assertFalse(
                dataframe.duplicated().any()
            )

        self.assertEqual(len(result.inconsistent_matches), 2)
        self.assertEqual(len(result.inconsistent_odds), 2)

        self.assertEqual(result.stats.sportsdb_events, 4)
        self.assertEqual(result.stats.odds_events, 5)

if __name__ == "__main__":
    unittest.main()
