
"""Integration tests for the cross-provider event matching pipeline."""

import unittest
from copy import deepcopy

import pandas as pd
from pandas.testing import assert_frame_equal

from processing.sportsdb_normalizer import normalize_matches
from processing.odds_normalizer import normalize_odds
from processing.data_cleaning import clean_matches, clean_odds
from processing.data_quality import validate_matches, validate_odds
from processing.event_matcher import match_events


class TestEventMatchingIntegration(unittest.TestCase):

    @staticmethod
    def _sportsdb_event(**overrides) -> dict:
        """Create a synthetic raw SportsDB event."""

        event = {
            "idEvent": "S001",
            "idLeague": "4328",
            "strLeague": "English Premier League",
            "strSport": "Soccer",
            "strSeason": "2026-2027",
            "strHomeTeam": "Fulham",
            "strAwayTeam": "Brentford",
            "idHomeTeam": "T001",
            "idAwayTeam": "T002",
            "strTimestamp": "2026-12-12T15:00:00",
            "intRound": "15",
            "intHomeScore": None,
            "intAwayScore": None,
            "strStatus": "NS",
            "strVenue": "Test Stadium",
            "strCountry": "England"
        }

        event.update(overrides)

        return event

    @staticmethod
    def _bookmaker(
        bookmaker_key: str = "bookmaker_a",
        home_team: str = "Fulham",
        away_team: str = "Brentford",
        last_update: str = "2026-12-12T12:00:00Z",
        home_price: float = 1.80,
        away_price: float = 4.20,
        draw_price: float = 3.50
    ) -> dict:
        """Create a bookmaker with a complete h2h market."""

        return {
            "key": bookmaker_key,
            "title": bookmaker_key,
            "last_update": last_update,
            "markets": [
                {
                    "key": "h2h",
                    "last_update": last_update,
                    "outcomes": [
                        {
                            "name": home_team,
                            "price": home_price
                        },
                        {
                            "name": away_team,
                            "price": away_price
                        },
                        {
                            "name": "Draw",
                            "price": draw_price
                        }
                    ]
                }
            ]
        }

    def _odds_event(
        self,
        event_id: str = "O001",
        sport_key: str = "soccer_epl",
        home_team: str = "Fulham",
        away_team: str = "Brentford",
        commence_time: str = "2026-12-12T15:00:00Z",
        bookmakers: list[dict] | None = None
    ) -> dict:
        """Create a synthetic raw Odds API event."""

        if bookmakers is None:
            bookmakers = [
                self._bookmaker(
                    home_team=home_team,
                    away_team=away_team
                )
            ]

        return {
            "id": event_id,
            "sport_key": sport_key,
            "sport_title": "EPL",
            "commence_time": commence_time,
            "home_team": home_team,
            "away_team": away_team,
            "bookmakers": bookmakers
        }

    def setUp(self) -> None:
        """Create fresh raw input data for each test."""

        self.raw_matches = [
            self._sportsdb_event()
        ]

        self.raw_odds = [
            self._odds_event()
        ]

    @staticmethod
    def _run_pipeline(
        raw_matches: list[dict],
        raw_odds: list[dict]
    ) -> dict:
        """Execute the complete in-memory processing pipeline."""

        normalized_matches = normalize_matches(raw_matches)
        normalized_odds = normalize_odds(raw_odds)

        cleaned_matches = clean_matches(normalized_matches)
        cleaned_odds = clean_odds(normalized_odds)

        validated_matches = validate_matches(
            cleaned_matches.accepted
        )

        validated_odds = validate_odds(
            cleaned_odds.accepted
        )

        matching_result = match_events(
            validated_matches.accepted,
            validated_odds.accepted
        )

        return {
            "normalized_matches": normalized_matches,
            "normalized_odds": normalized_odds,
            "cleaned_matches": cleaned_matches,
            "cleaned_odds": cleaned_odds,
            "validated_matches": validated_matches,
            "validated_odds": validated_odds,
            "matching_result": matching_result
        }

    # Full Processing Pipeline Tests

    def test_raw_json_to_matched_event(self):
        original_matches = deepcopy(self.raw_matches)
        original_odds = deepcopy(self.raw_odds)

        pipeline = self._run_pipeline(
            self.raw_matches,
            self.raw_odds
        )

        result = pipeline["matching_result"]

        self.assertEqual(
            len(pipeline["normalized_matches"]),
            1
        )

        self.assertEqual(
            len(pipeline["normalized_odds"]),
            3
        )

        self.assertEqual(
            len(pipeline["validated_matches"].accepted),
            1
        )

        self.assertEqual(
            len(pipeline["validated_odds"].accepted),
            3
        )

        self.assertEqual(len(result.matched), 1)

        matched = result.matched.iloc[0]

        self.assertEqual(matched["sportsdb_event_id"], "S001")
        self.assertEqual(matched["odds_event_id"], "O001")
        self.assertEqual(matched["sport_key"], "soccer_epl")
        self.assertEqual(matched["matching_method"], "exact")
        self.assertEqual(matched["timestamp_difference_seconds"], 0)

        self.assertTrue(result.unmatched_matches.empty)
        self.assertTrue(result.unmatched_odds.empty)
        self.assertTrue(result.ambiguous_matches.empty)
        self.assertTrue(result.ambiguous_odds.empty)
        self.assertTrue(result.inconsistent_matches.empty)
        self.assertTrue(result.inconsistent_odds.empty)

        self.assertEqual(self.raw_matches, original_matches)
        self.assertEqual(self.raw_odds, original_odds)

    def test_multiple_bookmakers_and_outcomes(self):
        raw_odds = [
            self._odds_event(
                bookmakers=[
                    self._bookmaker(
                        bookmaker_key="bookmaker_a"
                    ),
                    self._bookmaker(
                        bookmaker_key="bookmaker_b",
                        home_price=1.85
                    ),
                    self._bookmaker(
                        bookmaker_key="bookmaker_c",
                        home_price=1.90
                    )
                ]
            )
        ]

        pipeline = self._run_pipeline(
            self.raw_matches,
            raw_odds
        )

        accepted_odds = pipeline["validated_odds"].accepted
        result = pipeline["matching_result"]

        self.assertEqual(len(accepted_odds), 9)

        self.assertEqual(
            accepted_odds["bookmaker_key"].nunique(),
            3
        )

        self.assertEqual(
            set(accepted_odds["outcome_name"]),
            {"Fulham", "Brentford", "Draw"}
        )

        self.assertEqual(
            accepted_odds.groupby("bookmaker_key").size().tolist(),
            [3, 3, 3]
        )

        self.assertEqual(len(result.matched), 1)
        self.assertEqual(result.stats.odds_events, 1)
        self.assertEqual(result.stats.matched_events, 1)

        self.assertTrue(result.ambiguous_odds.empty)
        self.assertTrue(result.inconsistent_odds.empty)

        assert_frame_equal(
            accepted_odds,
            pipeline["normalized_odds"]
        )

    def test_historical_odds_preservation(self):
        raw_odds = [
            self._odds_event(
                bookmakers=[
                    self._bookmaker(
                        bookmaker_key="bookmaker_a",
                        last_update="2026-12-12T12:00:00Z",
                        home_price=1.80
                    )
                ]
            ),
            self._odds_event(
                bookmakers=[
                    self._bookmaker(
                        bookmaker_key="bookmaker_a",
                        last_update="2026-12-12T13:00:00Z",
                        home_price=1.95
                    )
                ]
            )
        ]

        pipeline = self._run_pipeline(
            self.raw_matches,
            raw_odds
        )

        accepted_odds = pipeline["validated_odds"].accepted
        result = pipeline["matching_result"]

        self.assertEqual(len(accepted_odds), 6)

        self.assertEqual(
            accepted_odds["market_last_update"].nunique(),
            2
        )

        self.assertEqual(
            pipeline["cleaned_odds"].stats.exact_duplicates_removed,
            0
        )

        self.assertEqual(
            pipeline["cleaned_odds"].stats.conflicting_rows,
            0
        )

        self.assertEqual(
            pipeline["validated_odds"].stats.rejected_rows,
            0
        )

        home_odds = accepted_odds.loc[
            accepted_odds["outcome_name"] == "Fulham"
        ].sort_values("market_last_update")

        self.assertEqual(
            home_odds["price"].tolist(),
            [1.80, 1.95]
        )

        self.assertEqual(len(result.matched), 1)
        self.assertEqual(result.stats.odds_events, 1)

        enriched_odds = accepted_odds.merge(
            result.matched[
                ["odds_event_id", "sportsdb_event_id"]
            ],
            left_on="event_id",
            right_on="odds_event_id",
            how="left",
            validate="many_to_one"
        )

        self.assertEqual(len(enriched_odds), 6)

        self.assertEqual(
            set(enriched_odds["sportsdb_event_id"]),
            {"S001"}
        )

        assert_frame_equal(
            enriched_odds[accepted_odds.columns],
            accepted_odds
        )

    def test_multiple_independent_events(self):
        raw_matches = [
            self._sportsdb_event(),
            self._sportsdb_event(
                idEvent="S002",
                strHomeTeam="Arsenal",
                strAwayTeam="Chelsea",
                idHomeTeam="T003",
                idAwayTeam="T004"
            )
        ]

        raw_odds = [
            self._odds_event(
                event_id="O002",
                home_team="Arsenal",
                away_team="Chelsea"
            ),
            self._odds_event()
        ]

        pipeline = self._run_pipeline(
            raw_matches,
            raw_odds
        )

        result = pipeline["matching_result"]

        self.assertEqual(
            len(pipeline["validated_matches"].accepted),
            2
        )

        self.assertEqual(
            len(pipeline["validated_odds"].accepted),
            6
        )

        self.assertEqual(len(result.matched), 2)

        event_mapping = dict(zip(
            result.matched["sportsdb_event_id"],
            result.matched["odds_event_id"],
            strict=True
        ))

        self.assertEqual(
            event_mapping,
            {
                "S001": "O001",
                "S002": "O002"
            }
        )

        self.assertEqual(result.stats.matched_events, 2)

        self.assertTrue(result.unmatched_matches.empty)
        self.assertTrue(result.unmatched_odds.empty)
        self.assertTrue(result.ambiguous_matches.empty)
        self.assertTrue(result.ambiguous_odds.empty)

    def test_exact_duplicates_removed_before_matching(self):
        raw_matches = [
            self._sportsdb_event(),
            self._sportsdb_event()
        ]

        raw_odds = [
            self._odds_event(),
            self._odds_event()
        ]

        pipeline = self._run_pipeline(
            raw_matches,
            raw_odds
        )

        cleaned_matches = pipeline["cleaned_matches"]
        cleaned_odds = pipeline["cleaned_odds"]
        result = pipeline["matching_result"]

        self.assertEqual(
            len(pipeline["normalized_matches"]),
            2
        )

        self.assertEqual(
            len(pipeline["normalized_odds"]),
            6
        )

        self.assertEqual(
            cleaned_matches.stats.exact_duplicates_removed,
            1
        )

        self.assertEqual(
            cleaned_odds.stats.exact_duplicates_removed,
            3
        )

        self.assertEqual(len(cleaned_matches.accepted), 1)
        self.assertEqual(len(cleaned_odds.accepted), 3)

        self.assertEqual(cleaned_matches.stats.rejected_rows, 0)
        self.assertEqual(cleaned_odds.stats.rejected_rows, 0)

        self.assertEqual(len(result.matched), 1)

        self.assertEqual(result.stats.sportsdb_events, 1)
        self.assertEqual(result.stats.odds_events, 1)

        self.assertTrue(result.inconsistent_matches.empty)
        self.assertTrue(result.inconsistent_odds.empty)

    def test_invalid_sportsdb_records_excluded(self):
        raw_matches = [
            self._sportsdb_event(),
            self._sportsdb_event(
                idEvent="S002",
                strHomeTeam="Arsenal",
                strAwayTeam="Chelsea",
                idHomeTeam="T003",
                idAwayTeam="T004",
                intHomeScore="-1"
            )
        ]

        raw_odds = [
            self._odds_event(),
            self._odds_event(
                event_id="O002",
                home_team="Arsenal",
                away_team="Chelsea"
            )
        ]

        pipeline = self._run_pipeline(
            raw_matches,
            raw_odds
        )

        validated_matches = pipeline["validated_matches"]
        result = pipeline["matching_result"]

        self.assertEqual(
            len(pipeline["cleaned_matches"].accepted),
            2
        )

        self.assertEqual(len(validated_matches.accepted), 1)
        self.assertEqual(len(validated_matches.rejected), 1)

        self.assertEqual(
            set(validated_matches.rejected["event_id"]),
            {"S002"}
        )

        self.assertEqual(
            set(validated_matches.rejected["validation_reason"]),
            {"negative_home_score"}
        )

        self.assertEqual(len(result.matched), 1)

        self.assertEqual(
            set(result.matched["sportsdb_event_id"]),
            {"S001"}
        )

        self.assertEqual(
            set(result.unmatched_odds["event_id"]),
            {"O002"}
        )

        self.assertEqual(
            set(result.unmatched_odds["reason"]),
            {"no_matching_event"}
        )

        self.assertEqual(result.stats.sportsdb_events, 1)
        self.assertEqual(result.stats.odds_events, 2)
        self.assertEqual(result.stats.matched_events, 1)
        self.assertEqual(result.stats.unmatched_odds_events, 1)

    # Data Quality & Failure Propagation Tests

    def test_invalid_odds_records_excluded(self):
        raw_odds = [
            self._odds_event(
                bookmakers=[
                    self._bookmaker(
                        bookmaker_key="bookmaker_a"
                    ),
                    self._bookmaker(
                        bookmaker_key="bookmaker_b",
                        home_price=0.90
                    )
                ]
            )
        ]

        pipeline = self._run_pipeline(
            self.raw_matches,
            raw_odds
        )

        validated_odds = pipeline["validated_odds"]
        result = pipeline["matching_result"]

        self.assertEqual(
            len(pipeline["normalized_odds"]),
            6
        )

        self.assertEqual(
            len(pipeline["cleaned_odds"].accepted),
            6
        )

        self.assertEqual(len(validated_odds.accepted), 3)
        self.assertEqual(len(validated_odds.rejected), 3)

        self.assertEqual(
            set(validated_odds.accepted["bookmaker_key"]),
            {"bookmaker_a"}
        )

        self.assertEqual(
            set(validated_odds.rejected["bookmaker_key"]),
            {"bookmaker_b"}
        )

        invalid_home = validated_odds.rejected.loc[
            validated_odds.rejected["outcome_name"] == "Fulham"
        ]

        self.assertEqual(
            invalid_home.iloc[0]["validation_reason"],
            "invalid_price;incomplete_market"
        )

        self.assertEqual(
            validated_odds.stats.record_failure_rows,
            1
        )

        self.assertEqual(
            validated_odds.stats.market_failure_rows,
            3
        )

        self.assertEqual(len(result.matched), 1)
        self.assertEqual(result.stats.odds_events, 1)

    def test_incomplete_betting_market_excluded(self):
        bookmaker = self._bookmaker()

        bookmaker["markets"][0]["outcomes"] = [
            outcome
            for outcome in bookmaker["markets"][0]["outcomes"]
            if outcome["name"] != "Draw"
        ]

        raw_odds = [
            self._odds_event(
                bookmakers=[bookmaker]
            )
        ]

        pipeline = self._run_pipeline(
            self.raw_matches,
            raw_odds
        )

        validated_odds = pipeline["validated_odds"]
        result = pipeline["matching_result"]

        self.assertEqual(
            len(pipeline["normalized_odds"]),
            2
        )

        self.assertTrue(validated_odds.accepted.empty)
        self.assertEqual(len(validated_odds.rejected), 2)

        self.assertEqual(
            set(validated_odds.rejected["validation_reason"]),
            {"incomplete_market"}
        )

        self.assertEqual(
            validated_odds.stats.record_failure_rows,
            0
        )

        self.assertEqual(
            validated_odds.stats.market_failure_rows,
            2
        )

        self.assertTrue(result.matched.empty)

        self.assertEqual(
            set(result.unmatched_matches["event_id"]),
            {"S001"}
        )

        self.assertEqual(
            set(result.unmatched_matches["reason"]),
            {"no_league_coverage"}
        )

        self.assertEqual(result.stats.odds_events, 0)

    def test_ambiguous_events_after_processing(self):
        raw_odds = [
            self._odds_event(event_id="O001"),
            self._odds_event(event_id="O002")
        ]

        pipeline = self._run_pipeline(
            self.raw_matches,
            raw_odds
        )

        result = pipeline["matching_result"]

        self.assertEqual(
            len(pipeline["validated_odds"].accepted),
            6
        )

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

        self.assertEqual(
            result.stats.ambiguous_sportsdb_events,
            1
        )

        self.assertEqual(
            result.stats.ambiguous_odds_events,
            2
        )

        self.assertTrue(result.unmatched_matches.empty)
        self.assertTrue(result.unmatched_odds.empty)

    def test_inconsistent_odds_metadata_after_processing(self):
        raw_odds = [
            self._odds_event(
                event_id="O001",
                commence_time="2026-12-12T15:00:00Z",
                bookmakers=[
                    self._bookmaker(
                        bookmaker_key="bookmaker_a"
                    )
                ]
            ),
            self._odds_event(
                event_id="O001",
                commence_time="2026-12-12T16:00:00Z",
                bookmakers=[
                    self._bookmaker(
                        bookmaker_key="bookmaker_b"
                    )
                ]
            )
        ]

        pipeline = self._run_pipeline(
            self.raw_matches,
            raw_odds
        )

        result = pipeline["matching_result"]

        self.assertEqual(
            len(pipeline["cleaned_odds"].accepted),
            6
        )

        self.assertEqual(
            len(pipeline["validated_odds"].accepted),
            6
        )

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

        self.assertEqual(
            set(result.ambiguous_matches["event_id"]),
            {"S001"}
        )

        self.assertEqual(
            set(result.ambiguous_matches["reason"]),
            {"inconsistent_candidate_conflict"}
        )

        self.assertTrue(result.unmatched_odds.empty)
        self.assertTrue(result.ambiguous_odds.empty)

    def test_empty_accepted_datasets_after_validation(self):
        raw_matches = [
            self._sportsdb_event(
                intHomeScore="-1"
            )
        ]

        raw_odds = [
            self._odds_event(
                bookmakers=[
                    self._bookmaker(
                        home_price=0.90
                    )
                ]
            )
        ]

        pipeline = self._run_pipeline(
            raw_matches,
            raw_odds
        )

        validated_matches = pipeline["validated_matches"]
        validated_odds = pipeline["validated_odds"]
        result = pipeline["matching_result"]

        self.assertTrue(validated_matches.accepted.empty)
        self.assertTrue(validated_odds.accepted.empty)

        self.assertEqual(len(validated_matches.rejected), 1)
        self.assertEqual(len(validated_odds.rejected), 3)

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

        self.assertTrue(
            all(
                value == 0
                for value in vars(result.stats).values()
            )
        )

    def test_complete_pipeline_data_reconciliation(self):
        raw_matches = [
            self._sportsdb_event(),
            self._sportsdb_event(),
            self._sportsdb_event(
                idEvent="S002",
                strHomeTeam=None
            ),
            self._sportsdb_event(
                idEvent="S003",
                strHomeTeam="Arsenal",
                strAwayTeam="Chelsea",
                intHomeScore="-1"
            ),
            self._sportsdb_event(
                idEvent="S004",
                strHomeTeam="Liverpool",
                strAwayTeam="Everton"
            )
        ]

        raw_odds = [
            self._odds_event(),
            self._odds_event(),
            self._odds_event(
                event_id="O002",
                home_team="Arsenal",
                away_team="Chelsea"
            ),
            self._odds_event(
                event_id="O003",
                home_team="Liverpool",
                away_team="Everton",
                bookmakers=[
                    self._bookmaker(
                        home_team="Liverpool",
                        away_team="Everton",
                        home_price=0.90
                    )
                ]
            )
        ]

        pipeline = self._run_pipeline(
            raw_matches,
            raw_odds
        )

        for source in ["matches", "odds"]:
            with self.subTest(source=source):
                normalized = pipeline[f"normalized_{source}"]
                cleaned = pipeline[f"cleaned_{source}"]
                validated = pipeline[f"validated_{source}"]

                self.assertEqual(
                    len(normalized),
                    len(cleaned.accepted)
                    + len(cleaned.rejected)
                    + cleaned.stats.exact_duplicates_removed
                )

                self.assertEqual(
                    len(cleaned.accepted),
                    len(validated.accepted)
                    + len(validated.rejected)
                )

                self.assertEqual(
                    len(normalized),
                    len(validated.accepted)
                    + len(validated.rejected)
                    + len(cleaned.rejected)
                    + cleaned.stats.exact_duplicates_removed
                )

        self.assertEqual(
            len(pipeline["normalized_matches"]),
            5
        )

        self.assertEqual(
            pipeline["cleaned_matches"].stats.exact_duplicates_removed,
            1
        )

        self.assertEqual(
            len(pipeline["cleaned_matches"].rejected),
            1
        )

        self.assertEqual(
            len(pipeline["validated_matches"].rejected),
            1
        )

        self.assertEqual(
            len(pipeline["validated_matches"].accepted),
            2
        )

        self.assertEqual(
            len(pipeline["normalized_odds"]),
            12
        )

        self.assertEqual(
            pipeline["cleaned_odds"].stats.exact_duplicates_removed,
            3
        )

        self.assertEqual(
            len(pipeline["cleaned_odds"].rejected),
            0
        )

        self.assertEqual(
            len(pipeline["validated_odds"].rejected),
            3
        )

        self.assertEqual(
            len(pipeline["validated_odds"].accepted),
            6
        )

        result = pipeline["matching_result"]
        stats = result.stats

        self.assertEqual(stats.sportsdb_events, 2)
        self.assertEqual(stats.odds_events, 2)
        self.assertEqual(stats.matched_events, 1)

        self.assertEqual(
            set(result.matched["sportsdb_event_id"]),
            {"S001"}
        )

        self.assertEqual(
            set(result.matched["odds_event_id"]),
            {"O001"}
        )

        self.assertEqual(
            set(result.unmatched_matches["event_id"]),
            {"S004"}
        )

        self.assertEqual(
            set(result.unmatched_odds["event_id"]),
            {"O002"}
        )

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

if __name__ == "__main__":
    unittest.main()
