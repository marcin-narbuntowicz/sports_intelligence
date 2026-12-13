
"""Automated tests for processing results storage."""

import json
import tempfile
import unittest

from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

from pandas.testing import assert_frame_equal

from config.settings import StorageConfig

from processing.data_cleaning import (
    CleaningResult,
    CleaningStats
)

from processing.data_quality import (
    ValidationResult,
    ValidationStats
)

from processing.event_matcher import (
    EventMatchingResult,
    EventMatchingStats
)

from storage.processing_storage import (
    save_normalized_data,
    save_cleaning_results,
    save_validation_results,
    save_event_matching_results,
    save_processing_stats
)


class TestProcessingStorage(unittest.TestCase):
    """Test persistence of processing results."""

    def setUp(self) -> None:
        """Create an isolated storage environment."""

        self.temp_directory = tempfile.TemporaryDirectory()

        self.addCleanup(
            self.temp_directory.cleanup
        )

        self.storage_directory = Path(
            self.temp_directory.name
        )

        self.generated_at = datetime(
            2026, 12, 13, 12, 0, 0,
            tzinfo=timezone.utc
        )

        self.print_patcher = patch("builtins.print")

        self.print_patcher.start()

        self.addCleanup(
            self.print_patcher.stop
        )

        self.matches = pd.DataFrame({
            "event_id": ["SPORTSDB_001"],
            "league_id": ["4328"],
            "home_team": ["Team A"],
            "away_team": ["Team B"],
            "commence_time": pd.to_datetime(
                ["2026-12-13T15:00:00Z"],
                utc=True
            )
        })

        self.odds = pd.DataFrame({
            "event_id": [
                "ODDS_001",
                "ODDS_001",
                "ODDS_001"
            ],
            "bookmaker_key": [
                "test_bookmaker",
                "test_bookmaker",
                "test_bookmaker"
            ],
            "market_key": ["h2h", "h2h", "h2h"],
            "outcome_name": [
                "Team A",
                "Team B",
                "Draw"
            ],
            "price": [2.0, 3.5, 3.2]
        })

        self.rejected_matches = pd.DataFrame({
            "event_id": ["SPORTSDB_002"],
            "league_id": ["4328"],
            "home_team": [None],
            "away_team": ["Team C"],
            "commence_time": pd.to_datetime(
                ["2026-12-13T18:00:00Z"],
                utc=True
            ),
            "rejection_reason": [
                "missing_critical_values"
            ]
        })

        self.rejected_odds = pd.DataFrame({
            "event_id": ["ODDS_002"],
            "bookmaker_key": ["test_bookmaker"],
            "market_key": ["h2h"],
            "outcome_name": ["Team C"],
            "price": [np.nan],
            "rejection_reason": [
                "missing_critical_values"
            ]
        })

        self.matches_cleaning_result = CleaningResult(
            accepted=self.matches.copy(deep=True),
            rejected=self.rejected_matches.copy(deep=True),
            stats=CleaningStats(
                input_rows=2,
                accepted_rows=1,
                rejected_rows=1,
                missing_value_rows=1,
                exact_duplicates_removed=0,
                conflicting_rows=0
            )
        )

        self.odds_cleaning_result = CleaningResult(
            accepted=self.odds.copy(deep=True),
            rejected=self.rejected_odds.copy(deep=True),
            stats=CleaningStats(
                input_rows=4,
                accepted_rows=3,
                rejected_rows=1,
                missing_value_rows=1,
                exact_duplicates_removed=0,
                conflicting_rows=0
            )
        )

        self.invalid_matches = pd.DataFrame({
            "event_id": ["SPORTSDB_003"],
            "league_id": ["4328"],
            "home_team": ["Team C"],
            "away_team": ["Team C"],
            "commence_time": pd.to_datetime(
                ["2026-12-13T20:00:00Z"],
                utc=True
            ),
            "validation_reason": [
                "identical_teams"
            ]
        })

        self.invalid_odds = pd.DataFrame({
            "event_id": ["ODDS_003"],
            "bookmaker_key": ["test_bookmaker"],
            "market_key": ["h2h"],
            "outcome_name": ["Team C"],
            "price": [np.inf],
            "validation_reason": [
                "non_finite_price;incomplete_market"
            ]
        })

        self.matches_validation_result = ValidationResult(
            accepted=self.matches.copy(deep=True),
            rejected=self.invalid_matches.copy(deep=True),
            stats=ValidationStats(
                input_rows=2,
                accepted_rows=1,
                rejected_rows=1,
                record_failure_rows=1,
                market_failure_rows=0
            )
        )

        self.odds_validation_result = ValidationResult(
            accepted=self.odds.copy(deep=True),
            rejected=self.invalid_odds.copy(deep=True),
            stats=ValidationStats(
                input_rows=4,
                accepted_rows=3,
                rejected_rows=1,
                record_failure_rows=1,
                market_failure_rows=1
            )
        )

        self.matched_events = pd.DataFrame({
            "sportsdb_event_id": ["SPORTSDB_001"],
            "odds_event_id": ["ODDS_001"],
            "league_id": ["4328"],
            "sport_key": ["soccer_epl"],
            "sportsdb_home_team": ["Team A"],
            "sportsdb_away_team": ["Team B"],
            "odds_home_team": ["Team A"],
            "odds_away_team": ["Team B"],
            "sportsdb_commence_time": pd.to_datetime(
                ["2026-12-13T15:00:00Z"],
                utc=True
            ),
            "odds_commence_time": pd.to_datetime(
                ["2026-12-13T15:00:00Z"],
                utc=True
            ),
            "timestamp_difference_seconds": [0.0],
            "matching_method": ["exact"]
        })

        self.unmatched_matches = pd.DataFrame({
            "event_id": ["SPORTSDB_004"],
            "reason": ["no_league_coverage"]
        })

        self.unmatched_odds = pd.DataFrame({
            "event_id": ["ODDS_004"],
            "reason": ["no_matching_event"]
        })

        self.ambiguous_matches = pd.DataFrame({
            "event_id": ["SPORTSDB_005"],
            "reason": ["multiple_candidates"]
        })

        self.ambiguous_odds = pd.DataFrame({
            "event_id": ["ODDS_005"],
            "reason": ["multiple_candidates"]
        })

        self.inconsistent_matches = pd.DataFrame({
            "event_id": ["SPORTSDB_006"],
            "reason": ["inconsistent_event_metadata"]
        })

        self.inconsistent_odds = pd.DataFrame({
            "event_id": ["ODDS_006"],
            "reason": ["inconsistent_event_metadata"]
        })

        self.event_matching_result = EventMatchingResult(
            matched=self.matched_events.copy(deep=True),
            unmatched_matches=self.unmatched_matches.copy(deep=True),
            unmatched_odds=self.unmatched_odds.copy(deep=True),
            ambiguous_matches=self.ambiguous_matches.copy(deep=True),
            ambiguous_odds=self.ambiguous_odds.copy(deep=True),
            inconsistent_matches=self.inconsistent_matches.copy(deep=True),
            inconsistent_odds=self.inconsistent_odds.copy(deep=True),
            stats=EventMatchingStats(
                sportsdb_events=4,
                odds_events=4,
                matched_events=1,
                unmatched_sportsdb_events=1,
                unmatched_odds_events=1,
                ambiguous_sportsdb_events=1,
                ambiguous_odds_events=1,
                inconsistent_sportsdb_events=1,
                inconsistent_odds_events=1
            )
        )


    def _read_json(self, relative_path: str) -> object:
        """Read a JSON file from the test storage directory."""

        file_path = self.storage_directory / relative_path

        with file_path.open(
            "r",
            encoding="utf-8"
        ) as file:
            return json.load(file)


    def test_normalized_data_creates_expected_files(self):
        """Normalized datasets are saved in expected locations."""

        save_normalized_data(
            self.matches,
            self.odds,
            directory=self.storage_directory
        )

        self.assertTrue(
            (
                self.storage_directory
                / "normalized"
                / "matches.json"
            ).is_file()
        )

        self.assertTrue(
            (
                self.storage_directory
                / "normalized"
                / "odds.json"
            ).is_file()
        )

    def test_fixture_consistency(self):
        """Verify consistency of shared test fixtures."""

        self.assertEqual(len(self.matches), 1)
        self.assertEqual(len(self.odds), 3)

        for result in (
            self.matches_cleaning_result,
            self.odds_cleaning_result
        ):
            with self.subTest(stage="cleaning", result=result):
                self.assertEqual(
                    len(result.accepted),
                    result.stats.accepted_rows
                )

                self.assertEqual(
                    len(result.rejected),
                    result.stats.rejected_rows
                )

                self.assertEqual(
                    result.stats.input_rows,
                    result.stats.accepted_rows
                    + result.stats.rejected_rows
                    + result.stats.exact_duplicates_removed
                )

        for result in (
            self.matches_validation_result,
            self.odds_validation_result
        ):
            with self.subTest(stage="validation", result=result):
                self.assertEqual(
                    len(result.accepted),
                    result.stats.accepted_rows
                )

                self.assertEqual(
                    len(result.rejected),
                    result.stats.rejected_rows
                )

                self.assertEqual(
                    result.stats.input_rows,
                    result.stats.accepted_rows
                    + result.stats.rejected_rows
                )

        result = self.event_matching_result
        stats = result.stats

        self.assertEqual(
            len(result.matched),
            stats.matched_events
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

        for dataframe in (
            result.unmatched_matches,
            result.unmatched_odds,
            result.ambiguous_matches,
            result.ambiguous_odds,
            result.inconsistent_matches,
            result.inconsistent_odds
        ):
            self.assertEqual(len(dataframe), 1)

    def test_normalized_matches_json_content(self):
        """Verify normalized matches JSON content."""

        save_normalized_data(
            self.matches,
            self.odds,
            directory=self.storage_directory
        )

        saved_matches = self._read_json(
            "normalized/matches.json"
        )

        expected_matches = [
            {
                "event_id": "SPORTSDB_001",
                "league_id": "4328",
                "home_team": "Team A",
                "away_team": "Team B",
                "commence_time": "2026-12-13T15:00:00+00:00"
            }
        ]

        self.assertEqual(
            saved_matches,
            expected_matches
        )

    def test_normalized_odds_json_content(self):
        """Verify normalized odds JSON content."""

        save_normalized_data(
            self.matches,
            self.odds,
            directory=self.storage_directory
        )

        saved_odds = self._read_json(
            "normalized/odds.json"
        )

        expected_odds = [
            {
                "event_id": "ODDS_001",
                "bookmaker_key": "test_bookmaker",
                "market_key": "h2h",
                "outcome_name": "Team A",
                "price": 2.0
            },
            {
                "event_id": "ODDS_001",
                "bookmaker_key": "test_bookmaker",
                "market_key": "h2h",
                "outcome_name": "Team B",
                "price": 3.5
            },
            {
                "event_id": "ODDS_001",
                "bookmaker_key": "test_bookmaker",
                "market_key": "h2h",
                "outcome_name": "Draw",
                "price": 3.2
            }
        ]

        self.assertEqual(
            saved_odds,
            expected_odds
        )

    def test_normalized_empty_dataframes(self):
        """Empty normalized datasets produce empty JSON arrays."""

        save_normalized_data(
            self.matches.iloc[0:0],
            self.odds.iloc[0:0],
            directory=self.storage_directory
        )

        self.assertEqual(
            self._read_json("normalized/matches.json"),
            []
        )

        self.assertEqual(
            self._read_json("normalized/odds.json"),
            []
        )

    def test_normalized_utc_timestamp_serialization(self):
        """Timezone-aware timestamps are serialized in UTC."""

        matches = self.matches.copy(deep=True)

        matches["commence_time"] = pd.to_datetime(
            ["2026-12-13T16:00:00+01:00"]
        )

        save_normalized_data(
            matches,
            self.odds,
            directory=self.storage_directory
        )

        saved_matches = self._read_json(
            "normalized/matches.json"
        )

        self.assertEqual(
            saved_matches[0]["commence_time"],
            "2026-12-13T15:00:00+00:00"
        )

    def test_normalized_historical_odds_preserved(self):
        """Historical odds records remain unchanged during storage."""

        odds = self.odds.iloc[[0, 0]].copy(
            deep=True
        ).reset_index(drop=True)

        odds["price"] = [2.0, 2.2]

        odds["market_last_update"] = pd.to_datetime(
            [
                "2026-12-13T12:00:00Z",
                "2026-12-13T13:00:00Z"
            ],
            utc=True
        )

        save_normalized_data(
            self.matches,
            odds,
            directory=self.storage_directory
        )

        saved_odds = self._read_json(
            "normalized/odds.json"
        )

        self.assertEqual(len(saved_odds), 2)

        self.assertEqual(
            [record["price"] for record in saved_odds],
            [2.0, 2.2]
        )

        self.assertEqual(
            [
                record["market_last_update"]
                for record in saved_odds
            ],
            [
                "2026-12-13T12:00:00+00:00",
                "2026-12-13T13:00:00+00:00"
            ]
        )

    def test_cleaning_results_create_expected_files(self):
        """Cleaning results are saved in expected locations."""

        save_cleaning_results(
            self.matches_cleaning_result,
            self.odds_cleaning_result,
            directory=self.storage_directory
        )

        expected_files = [
            "cleaned/matches.json",
            "cleaned/odds.json",
            "diagnostics/cleaning_rejected_matches.json",
            "diagnostics/cleaning_rejected_odds.json"
        ]

        for relative_path in expected_files:
            with self.subTest(path=relative_path):
                self.assertTrue(
                    (
                        self.storage_directory / relative_path
                    ).is_file()
                )

    def test_cleaning_accepted_matches_content(self):
        """Accepted matches are preserved during storage."""

        save_cleaning_results(
            self.matches_cleaning_result,
            self.odds_cleaning_result,
            directory=self.storage_directory
        )

        saved_matches = self._read_json(
            "cleaned/matches.json"
        )

        self.assertEqual(
            saved_matches,
            [
                {
                    "event_id": "SPORTSDB_001",
                    "league_id": "4328",
                    "home_team": "Team A",
                    "away_team": "Team B",
                    "commence_time": "2026-12-13T15:00:00+00:00"
                }
            ]
        )

    def test_cleaning_accepted_odds_content(self):
        """Accepted odds records and prices are preserved."""

        save_cleaning_results(
            self.matches_cleaning_result,
            self.odds_cleaning_result,
            directory=self.storage_directory
        )

        saved_odds = self._read_json(
            "cleaned/odds.json"
        )

        expected_odds = [
            {
                "event_id": "ODDS_001",
                "bookmaker_key": "test_bookmaker",
                "market_key": "h2h",
                "outcome_name": outcome,
                "price": price
            }
            for outcome, price in (
                ("Team A", 2.0),
                ("Team B", 3.5),
                ("Draw", 3.2)
            )
        ]

        self.assertEqual(
            saved_odds,
            expected_odds
        )

    def test_cleaning_rejected_matches_content(self):
        """Rejected matches preserve missing values and reasons."""

        save_cleaning_results(
            self.matches_cleaning_result,
            self.odds_cleaning_result,
            directory=self.storage_directory
        )

        saved_matches = self._read_json(
            "diagnostics/cleaning_rejected_matches.json"
        )

        self.assertEqual(
            saved_matches,
            [
                {
                    "event_id": "SPORTSDB_002",
                    "league_id": "4328",
                    "home_team": None,
                    "away_team": "Team C",
                    "commence_time": "2026-12-13T18:00:00+00:00",
                    "rejection_reason": "missing_critical_values"
                }
            ]
        )

    def test_cleaning_rejected_odds_content(self):
        """Rejected odds preserve missing prices and reasons."""

        save_cleaning_results(
            self.matches_cleaning_result,
            self.odds_cleaning_result,
            directory=self.storage_directory
        )

        saved_odds = self._read_json(
            "diagnostics/cleaning_rejected_odds.json"
        )

        self.assertEqual(
            saved_odds,
            [
                {
                    "event_id": "ODDS_002",
                    "bookmaker_key": "test_bookmaker",
                    "market_key": "h2h",
                    "outcome_name": "Team C",
                    "price": None,
                    "rejection_reason": "missing_critical_values"
                }
            ]
        )

    def test_cleaning_empty_rejected_datasets(self):
        """Empty rejected datasets produce empty JSON arrays."""

        matches_result = CleaningResult(
            accepted=self.matches.copy(deep=True),
            rejected=self.rejected_matches.iloc[0:0].copy(),
            stats=CleaningStats(
                input_rows=1,
                accepted_rows=1,
                rejected_rows=0,
                missing_value_rows=0,
                exact_duplicates_removed=0,
                conflicting_rows=0
            )
        )

        odds_result = CleaningResult(
            accepted=self.odds.copy(deep=True),
            rejected=self.rejected_odds.iloc[0:0].copy(),
            stats=CleaningStats(
                input_rows=3,
                accepted_rows=3,
                rejected_rows=0,
                missing_value_rows=0,
                exact_duplicates_removed=0,
                conflicting_rows=0
            )
        )

        save_cleaning_results(
            matches_result,
            odds_result,
            directory=self.storage_directory
        )

        self.assertEqual(
            self._read_json(
                "diagnostics/cleaning_rejected_matches.json"
            ),
            []
        )

        self.assertEqual(
            self._read_json(
                "diagnostics/cleaning_rejected_odds.json"
            ),
            []
        )

    def test_validation_results_create_expected_files(self):
        """Validation results are saved in expected locations."""

        save_validation_results(
            self.matches_validation_result,
            self.odds_validation_result,
            directory=self.storage_directory
        )

        expected_files = [
            "validated/matches.json",
            "validated/odds.json",
            "diagnostics/validation_rejected_matches.json",
            "diagnostics/validation_rejected_odds.json"
        ]

        for relative_path in expected_files:
            with self.subTest(path=relative_path):
                self.assertTrue(
                    (
                        self.storage_directory / relative_path
                    ).is_file()
                )

    def test_validation_accepted_matches_content(self):
        """Validated matches are preserved during storage."""

        save_validation_results(
            self.matches_validation_result,
            self.odds_validation_result,
            directory=self.storage_directory
        )

        self.assertEqual(
            self._read_json("validated/matches.json"),
            [
                {
                    "event_id": "SPORTSDB_001",
                    "league_id": "4328",
                    "home_team": "Team A",
                    "away_team": "Team B",
                    "commence_time": "2026-12-13T15:00:00+00:00"
                }
            ]
        )

    def test_validation_accepted_odds_content(self):
        """Validated odds records and prices are preserved."""

        save_validation_results(
            self.matches_validation_result,
            self.odds_validation_result,
            directory=self.storage_directory
        )

        expected_odds = [
            {
                "event_id": "ODDS_001",
                "bookmaker_key": "test_bookmaker",
                "market_key": "h2h",
                "outcome_name": outcome,
                "price": price
            }
            for outcome, price in (
                ("Team A", 2.0),
                ("Team B", 3.5),
                ("Draw", 3.2)
            )
        ]

        self.assertEqual(
            self._read_json("validated/odds.json"),
            expected_odds
        )

    def test_validation_rejected_matches_content(self):
        """Rejected matches preserve validation reasons."""

        save_validation_results(
            self.matches_validation_result,
            self.odds_validation_result,
            directory=self.storage_directory
        )

        self.assertEqual(
            self._read_json(
                "diagnostics/validation_rejected_matches.json"
            ),
            [
                {
                    "event_id": "SPORTSDB_003",
                    "league_id": "4328",
                    "home_team": "Team C",
                    "away_team": "Team C",
                    "commence_time": "2026-12-13T20:00:00+00:00",
                    "validation_reason": "identical_teams"
                }
            ]
        )

    def test_validation_rejected_odds_content(self):
        """Rejected odds preserve infinity and validation reasons."""

        save_validation_results(
            self.matches_validation_result,
            self.odds_validation_result,
            directory=self.storage_directory
        )

        self.assertEqual(
            self._read_json(
                "diagnostics/validation_rejected_odds.json"
            ),
            [
                {
                    "event_id": "ODDS_003",
                    "bookmaker_key": "test_bookmaker",
                    "market_key": "h2h",
                    "outcome_name": "Team C",
                    "price": "Infinity",
                    "validation_reason":
                        "non_finite_price;incomplete_market"
                }
            ]
        )

    def test_validation_empty_rejected_datasets(self):
        """Empty rejected datasets produce empty JSON arrays."""

        matches_result = ValidationResult(
            accepted=self.matches.copy(deep=True),
            rejected=self.invalid_matches.iloc[0:0].copy(),
            stats=ValidationStats(
                input_rows=1,
                accepted_rows=1,
                rejected_rows=0,
                record_failure_rows=0,
                market_failure_rows=0
            )
        )

        odds_result = ValidationResult(
            accepted=self.odds.copy(deep=True),
            rejected=self.invalid_odds.iloc[0:0].copy(),
            stats=ValidationStats(
                input_rows=3,
                accepted_rows=3,
                rejected_rows=0,
                record_failure_rows=0,
                market_failure_rows=0
            )
        )

        save_validation_results(
            matches_result,
            odds_result,
            directory=self.storage_directory
        )

        self.assertEqual(
            self._read_json(
                "diagnostics/validation_rejected_matches.json"
            ),
            []
        )

        self.assertEqual(
            self._read_json(
                "diagnostics/validation_rejected_odds.json"
            ),
            []
        )


    def test_event_matching_creates_expected_files(self):
        """Event matching results create all seven JSON files."""

        save_event_matching_results(
            self.event_matching_result,
            directory=self.storage_directory
        )

        expected_files = [
            "matched/event_mapping.json",
            "diagnostics/unmatched_matches.json",
            "diagnostics/unmatched_odds.json",
            "diagnostics/ambiguous_matches.json",
            "diagnostics/ambiguous_odds.json",
            "diagnostics/inconsistent_matches.json",
            "diagnostics/inconsistent_odds.json"
        ]

        for relative_path in expected_files:
            with self.subTest(path=relative_path):
                self.assertTrue(
                    (
                        self.storage_directory / relative_path
                    ).is_file()
                )

    def test_event_matching_mapping_content(self):
        """Matched events preserve both provider IDs and metadata."""

        save_event_matching_results(
            self.event_matching_result,
            directory=self.storage_directory
        )

        expected_mapping = [
            {
                "sportsdb_event_id": "SPORTSDB_001",
                "odds_event_id": "ODDS_001",
                "league_id": "4328",
                "sport_key": "soccer_epl",
                "sportsdb_home_team": "Team A",
                "sportsdb_away_team": "Team B",
                "odds_home_team": "Team A",
                "odds_away_team": "Team B",
                "sportsdb_commence_time":
                    "2026-12-13T15:00:00+00:00",
                "odds_commence_time":
                    "2026-12-13T15:00:00+00:00",
                "timestamp_difference_seconds": 0.0,
                "matching_method": "exact"
            }
        ]

        self.assertEqual(
            self._read_json("matched/event_mapping.json"),
            expected_mapping
        )

    def test_event_matching_unmatched_matches_content(self):
        """Unmatched SportsDB events preserve diagnostic reasons."""

        save_event_matching_results(
            self.event_matching_result,
            directory=self.storage_directory
        )

        self.assertEqual(
            self._read_json(
                "diagnostics/unmatched_matches.json"
            ),
            [
                {
                    "event_id": "SPORTSDB_004",
                    "reason": "no_league_coverage"
                }
            ]
        )

    def test_event_matching_unmatched_odds_content(self):
        """Unmatched Odds API events preserve diagnostic reasons."""

        save_event_matching_results(
            self.event_matching_result,
            directory=self.storage_directory
        )

        self.assertEqual(
            self._read_json(
                "diagnostics/unmatched_odds.json"
            ),
            [
                {
                    "event_id": "ODDS_004",
                    "reason": "no_matching_event"
                }
            ]
        )

    def test_event_matching_ambiguous_matches_content(self):
        """Ambiguous SportsDB events preserve diagnostic reasons."""

        save_event_matching_results(
            self.event_matching_result,
            directory=self.storage_directory
        )

        self.assertEqual(
            self._read_json(
                "diagnostics/ambiguous_matches.json"
            ),
            [
                {
                    "event_id": "SPORTSDB_005",
                    "reason": "multiple_candidates"
                }
            ]
        )

    def test_event_matching_ambiguous_odds_content(self):
        """Ambiguous Odds API events preserve diagnostic reasons."""

        save_event_matching_results(
            self.event_matching_result,
            directory=self.storage_directory
        )

        self.assertEqual(
            self._read_json(
                "diagnostics/ambiguous_odds.json"
            ),
            [
                {
                    "event_id": "ODDS_005",
                    "reason": "multiple_candidates"
                }
            ]
        )

    def test_event_matching_inconsistent_matches_content(self):
        """Inconsistent SportsDB events preserve diagnostic reasons."""

        save_event_matching_results(
            self.event_matching_result,
            directory=self.storage_directory
        )

        self.assertEqual(
            self._read_json(
                "diagnostics/inconsistent_matches.json"
            ),
            [
                {
                    "event_id": "SPORTSDB_006",
                    "reason": "inconsistent_event_metadata"
                }
            ]
        )

    def test_event_matching_inconsistent_odds_content(self):
        """Inconsistent Odds API events preserve diagnostic reasons."""

        save_event_matching_results(
            self.event_matching_result,
            directory=self.storage_directory
        )

        self.assertEqual(
            self._read_json(
                "diagnostics/inconsistent_odds.json"
            ),
            [
                {
                    "event_id": "ODDS_006",
                    "reason": "inconsistent_event_metadata"
                }
            ]
        )

    def test_event_matching_empty_results(self):
        """Empty matching results produce seven empty JSON arrays."""

        result = EventMatchingResult(
            matched=self.matched_events.iloc[0:0].copy(),
            unmatched_matches=self.unmatched_matches.iloc[0:0].copy(),
            unmatched_odds=self.unmatched_odds.iloc[0:0].copy(),
            ambiguous_matches=self.ambiguous_matches.iloc[0:0].copy(),
            ambiguous_odds=self.ambiguous_odds.iloc[0:0].copy(),
            inconsistent_matches=self.inconsistent_matches.iloc[0:0].copy(),
            inconsistent_odds=self.inconsistent_odds.iloc[0:0].copy(),
            stats=EventMatchingStats(
                sportsdb_events=0,
                odds_events=0,
                matched_events=0,
                unmatched_sportsdb_events=0,
                unmatched_odds_events=0,
                ambiguous_sportsdb_events=0,
                ambiguous_odds_events=0,
                inconsistent_sportsdb_events=0,
                inconsistent_odds_events=0
            )
        )

        save_event_matching_results(
            result,
            directory=self.storage_directory
        )

        expected_files = [
            "matched/event_mapping.json",
            "diagnostics/unmatched_matches.json",
            "diagnostics/unmatched_odds.json",
            "diagnostics/ambiguous_matches.json",
            "diagnostics/ambiguous_odds.json",
            "diagnostics/inconsistent_matches.json",
            "diagnostics/inconsistent_odds.json"
        ]

        for relative_path in expected_files:
            with self.subTest(path=relative_path):
                self.assertEqual(
                    self._read_json(relative_path),
                    []
                )

    def test_processing_stats_creates_metadata_file(self):
        """Processing statistics create the expected metadata file."""

        save_processing_stats(
            self.matches_cleaning_result,
            self.odds_cleaning_result,
            self.matches_validation_result,
            self.odds_validation_result,
            self.event_matching_result,
            directory=self.storage_directory,
            generated_at=self.generated_at
        )

        self.assertTrue(
            (
                self.storage_directory
                / "metadata"
                / "processing_stats.json"
            ).is_file()
        )

    def test_processing_stats_json_structure(self):
        """Processing statistics preserve the expected structure."""

        save_processing_stats(
            self.matches_cleaning_result,
            self.odds_cleaning_result,
            self.matches_validation_result,
            self.odds_validation_result,
            self.event_matching_result,
            directory=self.storage_directory,
            generated_at=self.generated_at
        )

        saved_stats = self._read_json(
            "metadata/processing_stats.json"
        )

        self.assertEqual(
            set(saved_stats),
            {
                "generated_at",
                "cleaning",
                "validation",
                "event_matching"
            }
        )

        self.assertEqual(
            set(saved_stats["cleaning"]),
            {"matches", "odds"}
        )

        self.assertEqual(
            set(saved_stats["validation"]),
            {"matches", "odds"}
        )

    def test_processing_stats_cleaning_content(self):
        """Cleaning statistics are preserved for both providers."""

        save_processing_stats(
            self.matches_cleaning_result,
            self.odds_cleaning_result,
            self.matches_validation_result,
            self.odds_validation_result,
            self.event_matching_result,
            directory=self.storage_directory,
            generated_at=self.generated_at
        )

        saved_stats = self._read_json(
            "metadata/processing_stats.json"
        )

        expected_cleaning = {
            "matches": {
                "input_rows": 2,
                "accepted_rows": 1,
                "rejected_rows": 1,
                "missing_value_rows": 1,
                "exact_duplicates_removed": 0,
                "conflicting_rows": 0
            },
            "odds": {
                "input_rows": 4,
                "accepted_rows": 3,
                "rejected_rows": 1,
                "missing_value_rows": 1,
                "exact_duplicates_removed": 0,
                "conflicting_rows": 0
            }
        }

        self.assertEqual(
            saved_stats["cleaning"],
            expected_cleaning
        )

    def test_processing_stats_validation_content(self):
        """Validation statistics are preserved for both providers."""

        save_processing_stats(
            self.matches_cleaning_result,
            self.odds_cleaning_result,
            self.matches_validation_result,
            self.odds_validation_result,
            self.event_matching_result,
            directory=self.storage_directory,
            generated_at=self.generated_at
        )

        saved_stats = self._read_json(
            "metadata/processing_stats.json"
        )

        expected_validation = {
            "matches": {
                "input_rows": 2,
                "accepted_rows": 1,
                "rejected_rows": 1,
                "record_failure_rows": 1,
                "market_failure_rows": 0
            },
            "odds": {
                "input_rows": 4,
                "accepted_rows": 3,
                "rejected_rows": 1,
                "record_failure_rows": 1,
                "market_failure_rows": 1
            }
        }

        self.assertEqual(
            saved_stats["validation"],
            expected_validation
        )

    def test_processing_stats_event_matching_content(self):
        """Event matching statistics are preserved."""

        save_processing_stats(
            self.matches_cleaning_result,
            self.odds_cleaning_result,
            self.matches_validation_result,
            self.odds_validation_result,
            self.event_matching_result,
            directory=self.storage_directory,
            generated_at=self.generated_at
        )

        saved_stats = self._read_json(
            "metadata/processing_stats.json"
        )

        expected_matching = {
            "sportsdb_events": 4,
            "odds_events": 4,
            "matched_events": 1,
            "unmatched_sportsdb_events": 1,
            "unmatched_odds_events": 1,
            "ambiguous_sportsdb_events": 1,
            "ambiguous_odds_events": 1,
            "inconsistent_sportsdb_events": 1,
            "inconsistent_odds_events": 1
        }

        self.assertEqual(
            saved_stats["event_matching"],
            expected_matching
        )

    def test_processing_stats_explicit_timestamp(self):
        """An explicitly provided timestamp is preserved."""

        save_processing_stats(
            self.matches_cleaning_result,
            self.odds_cleaning_result,
            self.matches_validation_result,
            self.odds_validation_result,
            self.event_matching_result,
            directory=self.storage_directory,
            generated_at=self.generated_at
        )

        saved_stats = self._read_json(
            "metadata/processing_stats.json"
        )

        self.assertEqual(
            saved_stats["generated_at"],
            "2026-12-13T12:00:00+00:00"
        )

    def test_processing_stats_default_utc_timestamp(self):
        """Default generation timestamp represents current UTC time."""

        before = datetime.now(timezone.utc)

        save_processing_stats(
            self.matches_cleaning_result,
            self.odds_cleaning_result,
            self.matches_validation_result,
            self.odds_validation_result,
            self.event_matching_result,
            directory=self.storage_directory
        )

        after = datetime.now(timezone.utc)

        saved_stats = self._read_json(
            "metadata/processing_stats.json"
        )

        generated_at = datetime.fromisoformat(
            saved_stats["generated_at"]
        )

        self.assertEqual(
            generated_at.tzinfo,
            timezone.utc
        )

        self.assertLessEqual(
            before,
            generated_at
        )

        self.assertLessEqual(
            generated_at,
            after
        )

    def test_processing_stats_deterministic_output(self):
        """Identical inputs and timestamps produce identical JSON."""

        file_path = (
            self.storage_directory
            / "metadata"
            / "processing_stats.json"
        )

        save_processing_stats(
            self.matches_cleaning_result,
            self.odds_cleaning_result,
            self.matches_validation_result,
            self.odds_validation_result,
            self.event_matching_result,
            directory=self.storage_directory,
            generated_at=self.generated_at
        )

        first_output = file_path.read_bytes()

        save_processing_stats(
            self.matches_cleaning_result,
            self.odds_cleaning_result,
            self.matches_validation_result,
            self.odds_validation_result,
            self.event_matching_result,
            directory=self.storage_directory,
            generated_at=self.generated_at
        )

        second_output = file_path.read_bytes()

        self.assertEqual(
            first_output,
            second_output
        )

    def test_default_storage_directory(self):
        """Default storage directory is obtained from configuration."""

        with patch.object(
            StorageConfig,
            "DEFAULT_DIRECTORY",
            self.storage_directory
        ):
            save_normalized_data(
                self.matches,
                self.odds
            )

        self.assertTrue(
            (
                self.storage_directory
                / "normalized"
                / "matches.json"
            ).is_file()
        )

        self.assertTrue(
            (
                self.storage_directory
                / "normalized"
                / "odds.json"
            ).is_file()
        )

    def test_explicit_string_storage_directory(self):
        """Storage accepts a directory provided as a string."""

        save_normalized_data(
            self.matches,
            self.odds,
            directory=str(self.storage_directory)
        )

        self.assertTrue(
            (
                self.storage_directory
                / "normalized"
                / "matches.json"
            ).is_file()
        )

        self.assertTrue(
            (
                self.storage_directory
                / "normalized"
                / "odds.json"
            ).is_file()
        )

    def test_relative_storage_directory(self):
        """Relative storage directories are resolved correctly."""

        import os

        relative_directory = os.path.relpath(
            self.storage_directory,
            Path.cwd()
        )

        save_normalized_data(
            self.matches,
            self.odds,
            directory=relative_directory
        )

        self.assertTrue(
            (
                self.storage_directory
                / "normalized"
                / "matches.json"
            ).is_file()
        )

        self.assertTrue(
            (
                self.storage_directory
                / "normalized"
                / "odds.json"
            ).is_file()
        )

    def test_normalized_positive_infinity(self):
        """Positive infinity is preserved in normalized data."""

        odds = self.odds.copy(deep=True)
        odds.loc[0, "price"] = np.inf

        save_normalized_data(
            self.matches,
            odds,
            directory=self.storage_directory
        )

        saved_odds = self._read_json(
            "normalized/odds.json"
        )

        self.assertEqual(
            saved_odds[0]["price"],
            "Infinity"
        )

        self.assertEqual(
            saved_odds[1]["price"],
            3.5
        )

    def test_normalized_negative_infinity(self):
        """Negative infinity is preserved in normalized data."""

        odds = self.odds.copy(deep=True)
        odds.loc[0, "price"] = -np.inf

        save_normalized_data(
            self.matches,
            odds,
            directory=self.storage_directory
        )

        saved_odds = self._read_json(
            "normalized/odds.json"
        )

        self.assertEqual(
            saved_odds[0]["price"],
            "-Infinity"
        )

    def test_cleaning_accepted_infinity(self):
        """Infinity is preserved before data quality validation."""

        self.odds_cleaning_result.accepted.loc[
            0, "price"
        ] = np.inf

        save_cleaning_results(
            self.matches_cleaning_result,
            self.odds_cleaning_result,
            directory=self.storage_directory
        )

        saved_odds = self._read_json(
            "cleaned/odds.json"
        )

        self.assertEqual(
            saved_odds[0]["price"],
            "Infinity"
        )

    def test_cleaning_rejected_infinity(self):
        """Cleaning diagnostics preserve non-finite prices."""

        self.odds_cleaning_result.rejected.loc[
            0, "price"
        ] = np.inf

        save_cleaning_results(
            self.matches_cleaning_result,
            self.odds_cleaning_result,
            directory=self.storage_directory
        )

        saved_odds = self._read_json(
            "diagnostics/cleaning_rejected_odds.json"
        )

        self.assertEqual(
            saved_odds[0]["price"],
            "Infinity"
        )

        self.assertEqual(
            saved_odds[0]["rejection_reason"],
            "missing_critical_values"
        )

    def test_validation_rejected_negative_infinity(self):
        """Validation diagnostics preserve negative infinity."""

        self.odds_validation_result.rejected.loc[
            0, "price"
        ] = -np.inf

        save_validation_results(
            self.matches_validation_result,
            self.odds_validation_result,
            directory=self.storage_directory
        )

        saved_odds = self._read_json(
            "diagnostics/validation_rejected_odds.json"
        )

        self.assertEqual(
            saved_odds[0]["price"],
            "-Infinity"
        )

    def test_validation_accepted_infinity_rejected(self):
        """Validated accepted data reject non-finite prices."""

        self.odds_validation_result.accepted.loc[
            0, "price"
        ] = np.inf

        with self.assertRaises(ValueError):
            save_validation_results(
                self.matches_validation_result,
                self.odds_validation_result,
                directory=self.storage_directory
            )

        self.assertFalse(
            (
                self.storage_directory
                / "validated"
                / "odds.json"
            ).exists()
        )

    def test_event_matching_infinity_rejected(self):
        """Matched event mapping rejects non-finite values."""

        self.event_matching_result.matched.loc[
            0, "timestamp_difference_seconds"
        ] = np.inf

        with self.assertRaises(ValueError):
            save_event_matching_results(
                self.event_matching_result,
                directory=self.storage_directory
            )

        self.assertFalse(
            (
                self.storage_directory
                / "matched"
                / "event_mapping.json"
            ).exists()
        )

    def test_normalized_duplicate_columns_rejected(self):
        """Duplicate DataFrame column names are rejected."""

        odds = pd.DataFrame(
            [[2.0, 3.5]],
            columns=["price", "price"]
        )

        with self.assertRaises(ValueError):
            save_normalized_data(
                self.matches,
                odds,
                directory=self.storage_directory
            )

        self.assertFalse(
            (
                self.storage_directory
                / "normalized"
                / "odds.json"
            ).exists()
        )

    def test_normalized_input_immutability(self):
        """Normalized input DataFrames remain unchanged."""

        odds = self.odds.copy(deep=True)

        odds.loc[0, "price"] = np.inf
        odds.loc[1, "price"] = -np.inf

        original_matches = self.matches.copy(deep=True)
        original_odds = odds.copy(deep=True)

        save_normalized_data(
            self.matches,
            odds,
            directory=self.storage_directory
        )

        assert_frame_equal(
            self.matches,
            original_matches
        )

        assert_frame_equal(
            odds,
            original_odds
        )

    def test_cleaning_input_immutability(self):
        """Cleaning result DataFrames remain unchanged."""

        self.odds_cleaning_result.accepted.loc[
            0, "price"
        ] = np.inf

        self.odds_cleaning_result.rejected.loc[
            0, "price"
        ] = -np.inf

        dataframes = (
            self.matches_cleaning_result.accepted,
            self.matches_cleaning_result.rejected,
            self.odds_cleaning_result.accepted,
            self.odds_cleaning_result.rejected
        )

        originals = [
            dataframe.copy(deep=True)
            for dataframe in dataframes
        ]

        save_cleaning_results(
            self.matches_cleaning_result,
            self.odds_cleaning_result,
            directory=self.storage_directory
        )

        for dataframe, original in zip(
            dataframes,
            originals
        ):
            assert_frame_equal(
                dataframe,
                original
            )

    def test_validation_input_immutability(self):
        """Validation result DataFrames remain unchanged."""

        dataframes = (
            self.matches_validation_result.accepted,
            self.matches_validation_result.rejected,
            self.odds_validation_result.accepted,
            self.odds_validation_result.rejected
        )

        originals = [
            dataframe.copy(deep=True)
            for dataframe in dataframes
        ]

        save_validation_results(
            self.matches_validation_result,
            self.odds_validation_result,
            directory=self.storage_directory
        )

        for dataframe, original in zip(
            dataframes,
            originals
        ):
            assert_frame_equal(
                dataframe,
                original
            )

    def test_processing_stats_naive_timestamp_rejected(self):
        """Metadata rejects timestamps without timezone information."""

        naive_timestamp = datetime(
            2026, 12, 13, 12, 0, 0
        )

        with self.assertRaises(ValueError):
            save_processing_stats(
                self.matches_cleaning_result,
                self.odds_cleaning_result,
                self.matches_validation_result,
                self.odds_validation_result,
                self.event_matching_result,
                directory=self.storage_directory,
                generated_at=naive_timestamp
            )

        self.assertFalse(
            (
                self.storage_directory
                / "metadata"
                / "processing_stats.json"
            ).exists()
        )

    def test_storage_failure_propagation(self):
        """Storage errors propagate to the calling component."""

        with patch(
            "storage.processing_storage.save_json",
            side_effect=OSError("Simulated storage failure")
        ) as mocked_save:

            with self.assertRaisesRegex(
                OSError,
                "Simulated storage failure"
            ):
                save_normalized_data(
                    self.matches,
                    self.odds,
                    directory=self.storage_directory
                )

            self.assertEqual(
                mocked_save.call_count,
                1
            )

        self.assertEqual(
            list(self.storage_directory.rglob("*.json")),
            []
        )
