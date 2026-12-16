"""Integration tests for the complete sports intelligence pipeline."""

import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from collectors.exceptions import (
    CollectorNetworkError,
    QuotaExhaustedError,
)
from config.league_mapping import(
    SPORTSDB_TO_ODDS_LEAGUE_MAPPING,
)
from config.settings import StorageConfig
from main import main
from pipeline.models import ExecutionStatus
from pipeline.orchestrator import run_pipeline


class TestPipelineIntegration(unittest.TestCase):
    """Verify integration between application and pipeline components."""

    def setUp(self):
        self.temp_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_directory.cleanup)

        self.storage_directory = (
            Path(self.temp_directory.name) / "data"
        )

        storage_patcher = patch.object(
            StorageConfig,
            "DEFAULT_DIRECTORY",
            self.storage_directory,
        )
        storage_patcher.start()
        self.addCleanup(storage_patcher.stop)

        network_patcher = patch(
            "requests.sessions.Session.request",
            side_effect=AssertionError(
                "Real HTTP requests are forbidden in integration tests."
            ),
        )
        self.mock_network = network_patcher.start()
        self.addCleanup(network_patcher.stop)

        sportsdb_patcher = patch(
            "pipeline.orchestrator.SportsDBCollector",
            autospec=True,
        )
        self.mock_sportsdb_class = sportsdb_patcher.start()
        self.addCleanup(sportsdb_patcher.stop)

        odds_patcher = patch(
            "pipeline.orchestrator.OddsCollector",
            autospec=True,
        )
        self.mock_odds_class = odds_patcher.start()
        self.addCleanup(odds_patcher.stop)

        self.mock_sportsdb = (
            self.mock_sportsdb_class.return_value
        )
        self.mock_odds = self.mock_odds_class.return_value

        sleep_patcher = patch(
            "pipeline.orchestrator.time.sleep"
        )
        self.mock_sleep = sleep_patcher.start()
        self.addCleanup(sleep_patcher.stop)

    def tearDown(self):
        self.mock_network.assert_not_called()

    def _read_json(self, relative_path: str):
        """Read a JSON file from temporary storage."""
        file_path = self.storage_directory / relative_path

        with file_path.open("r", encoding="utf-8") as file:
            return json.load(file)

    def _list_json_files(self) -> set[str]:
        """Return relative paths of all stored JSON files."""
        return {
            file_path.relative_to(
                self.storage_directory
            ).as_posix()
            for file_path in self.storage_directory.rglob("*.json")
        }

    def _run_pipeline(self):
        """Execute the real pipeline without terminal output."""
        with redirect_stdout(StringIO()):
            return run_pipeline()

    def _run_application(self) -> tuple[int, str]:
        """Execute the real application and capture its output."""
        output = StringIO()

        with redirect_stdout(output):
            exit_code = main()

        return exit_code, output.getvalue()

    def _create_sportsdb_event(
        self,
        league_id: str,
        league_name: str,
    ) -> dict:
        """Create a valid synthetic SportsDB event."""
        return {
            "idEvent": f"SPORTSDB_{league_id}",
            "idLeague": league_id,
            "strLeague": league_name,
            "strSport": "Soccer",
            "strSeason": "2026-2027",
            "strHomeTeam": f"Team A {league_id}",
            "strAwayTeam": f"Team B {league_id}",
            "idHomeTeam": f"HOME_{league_id}",
            "idAwayTeam": f"AWAY_{league_id}",
            "strTimestamp": "2026-12-12T15:00:00",
            "intRound": "15",
            "intHomeScore": None,
            "intAwayScore": None,
            "strStatus": "NS",
            "strVenue": "Test Stadium",
            "strCountry": "Test Country",
        }
    def _create_odds_event(
        self,
        league_id: str,
        sport_key: str,
    ) -> dict:
        """Create a valid synthetic Odds API event."""
        return {
            "id": f"ODDS_{league_id}",
            "sport_key": sport_key,
            "sport_title": sport_key,
            "commence_time": "2026-12-12T15:00:00Z",
            "home_team": f"Team A {league_id}",
            "away_team": f"Team B {league_id}",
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
                                    "name": f"Team A {league_id}",
                                    "price": 2.0,
                                },
                                {
                                    "name": f"Team B {league_id}",
                                    "price": 3.5,
                                },
                                {
                                    "name": "Draw",
                                    "price": 3.2,
                                },
                            ],
                        }
                    ],
                }
            ],
        }

    def _configure_successful_collection(self) -> None:
        """Configure complete responses from both data providers."""
        self.leagues = []
        self.matches_by_league = {}
        self.odds_by_sport = {}

        for league_id, sport_key in (
            SPORTSDB_TO_ODDS_LEAGUE_MAPPING.items()
        ):
            league_name = f"Test League {league_id}"

            self.leagues.append({
                "idLeague": league_id,
                "strLeague": league_name,
            })

            self.matches_by_league[league_id] = [
                self._create_sportsdb_event(
                    league_id,
                    league_name,
                )
            ]

            self.odds_by_sport[sport_key] = [
                self._create_odds_event(
                    league_id,
                    sport_key,
                )
            ]

        self.mock_sportsdb.get_leagues.return_value = (
            self.leagues
        )

        self.mock_sportsdb.get_matches.side_effect = (
            self.matches_by_league.__getitem__
        )

        self.mock_odds.get_odds.side_effect = (
            self.odds_by_sport.__getitem__
        )

    def _snapshot_json_files(self) -> dict[str, bytes]:
        """Capture the exact contents of stored JSON files."""
        return {
            file_path.relative_to(
                self.storage_directory
            ).as_posix(): file_path.read_bytes()
            for file_path in self.storage_directory.rglob("*.json")
        }

    def test_successful_application_execution(self):
        """PIT-001: Execute the complete application successfully."""
        self._configure_successful_collection()

        exit_code, output = self._run_application()

        expected_events = len(
            SPORTSDB_TO_ODDS_LEAGUE_MAPPING
        )

        self.assertEqual(exit_code, 0, output)

        self.assertIn("Status: SUCCESS", output)

        self.assertIn(
            f"SportsDB matches: {expected_events}",
            output,
        )

        self.assertIn(
            f"Odds events: {expected_events}",
            output,
        )

        self.assertIn(
            f"Matched events: {expected_events}",
            output,
        )

        self.mock_sportsdb_class.assert_called_once_with()
        self.mock_odds_class.assert_called_once_with()

        self.mock_sportsdb.get_leagues.assert_called_once_with()

        self.assertEqual(
            self.mock_sportsdb.get_matches.call_count,
            expected_events,
        )

        self.assertEqual(
            self.mock_odds.get_odds.call_count,
            expected_events,
        )

        expected_files = {
            "leagues.json",
            "matches.json",
            "odds.json",
            "normalized/matches.json",
            "normalized/odds.json",
            "cleaned/matches.json",
            "cleaned/odds.json",
            "validated/matches.json",
            "validated/odds.json",
            "matched/event_mapping.json",
            "diagnostics/cleaning_rejected_matches.json",
            "diagnostics/cleaning_rejected_odds.json",
            "diagnostics/validation_rejected_matches.json",
            "diagnostics/validation_rejected_odds.json",
            "diagnostics/unmatched_matches.json",
            "diagnostics/unmatched_odds.json",
            "diagnostics/ambiguous_matches.json",
            "diagnostics/ambiguous_odds.json",
            "diagnostics/inconsistent_matches.json",
            "diagnostics/inconsistent_odds.json",
            "metadata/processing_stats.json",
        }

        self.assertEqual(
            self._list_json_files(),
            expected_files,
        )

        self.assertEqual(
            self._read_json("leagues.json"),
            self.leagues,
        )

        self.assertEqual(
            len(self._read_json("matches.json")),
            expected_events,
        )

        self.assertEqual(
            len(self._read_json("odds.json")),
            expected_events,
        )

        for stage in ("normalized", "cleaned", "validated"):
            with self.subTest(stage=stage):
                self.assertEqual(
                    len(self._read_json(f"{stage}/matches.json")),
                    expected_events,
                )

                self.assertEqual(
                    len(self._read_json(f"{stage}/odds.json")),
                    expected_events * 3,
                )

        self.assertEqual(
            len(self._read_json("matched/event_mapping.json")),
            expected_events,
        )

        for relative_path in expected_files:
            if relative_path.startswith("diagnostics/"):
                with self.subTest(file=relative_path):
                    self.assertEqual(
                        self._read_json(relative_path),
                        [],
                    )

        stats = self._read_json(
            "metadata/processing_stats.json"
        )

        self.assertEqual(
            stats["event_matching"]["matched_events"],
            expected_events,
        )

        self.assertFalse(
            (self.storage_directory / "partial").exists()
        )
    def _assert_partial_storage(self) -> None:
        """Verify that only partial collection files exist."""
        expected_files = {
            "partial/leagues.json",
            "partial/matches.json",
            "partial/odds.json",
            "partial/collection_stats.json",
        }

        self.assertEqual(
            self._list_json_files(),
            expected_files,
        )

        for directory in (
            "normalized",
            "cleaned",
            "validated",
            "matched",
            "diagnostics",
            "metadata",
        ):
            with self.subTest(directory=directory):
                self.assertFalse(
                    (self.storage_directory / directory).exists()
                )

    def test_partial_collection(self):
        """PIT-002: Preserve available data after a collector failure."""
        self._configure_successful_collection()

        failed_league_id = "4331"

        def get_matches(league_id):
            if league_id == failed_league_id:
                raise CollectorNetworkError(
                    provider="SportsDB",
                    endpoint="eventsnextleague",
                    message="Simulated network failure.",
                )

            return self.matches_by_league[league_id]

        self.mock_sportsdb.get_matches.side_effect = (
            get_matches
        )

        exit_code, output = self._run_application()

        expected_events = len(
            SPORTSDB_TO_ODDS_LEAGUE_MAPPING
        )

        self.assertEqual(exit_code, 2, output)
        self.assertIn("Status: PARTIAL", output)

        self.assertIn(
            f"SportsDB matches: {expected_events - 1}",
            output,
        )

        self.assertIn(
            f"Odds events: {expected_events}",
            output,
        )

        self.assertIn("Matched events: 0", output)

        self.assertIn(
            f"Failed league IDs: {failed_league_id}",
            output,
        )

        self.assertEqual(
            self.mock_sportsdb.get_matches.call_count,
            expected_events,
        )

        self.assertEqual(
            self.mock_odds.get_odds.call_count,
            expected_events,
        )

        self._assert_partial_storage()

        self.assertEqual(
            self._read_json("partial/leagues.json"),
            self.leagues,
        )

        expected_matches = [
            match
            for league_id, matches in self.matches_by_league.items()
            if league_id != failed_league_id
            for match in matches
        ]

        self.assertEqual(
            self._read_json("partial/matches.json"),
            expected_matches,
        )

        self.assertEqual(
            len(self._read_json("partial/odds.json")),
            expected_events,
        )

        stats = self._read_json(
            "partial/collection_stats.json"
        )

        self.assertEqual(stats["status"], "PARTIAL")

        self.assertEqual(
            stats["sportsdb_matches"],
            expected_events - 1,
        )

        self.assertEqual(
            stats["odds_events"],
            expected_events,
        )

        self.assertEqual(
            stats["failed_league_ids"],
            [failed_league_id],
        )

        self.assertEqual(stats["missing_league_ids"], [])
        self.assertEqual(stats["failed_odds_sports"], [])
        self.assertEqual(stats["skipped_odds_sports"], [])

        self.assertEqual(
            stats["successful_league_ids"],
            [
                league_id
                for league_id in self.matches_by_league
                if league_id != failed_league_id
            ],
        )

        self.assertEqual(
            stats["successful_odds_sports"],
            list(self.odds_by_sport),
        )

    def test_quota_exhaustion_during_collection(self):
        """PIT-004: Stop odds requests after quota exhaustion."""
        self._configure_successful_collection()

        sport_keys = list(self.odds_by_sport)

        successful_sport = sport_keys[0]
        failed_sport = sport_keys[1]
        skipped_sports = sport_keys[2:]

        def get_odds(sport_key):
            if sport_key == failed_sport:
                raise QuotaExhaustedError(
                    provider="Odds API",
                    endpoint="odds",
                    message="Simulated API quota exhaustion.",
                    status_code=429,
                )

            return self.odds_by_sport[sport_key]

        self.mock_odds.get_odds.side_effect = get_odds

        result = self._run_pipeline()

        self.assertEqual(
            result.status,
            ExecutionStatus.PARTIAL,
            result.error_message,
        )

        self.assertEqual(int(result.status), 2)

        self.assertEqual(
            result.sportsdb_matches,
            len(SPORTSDB_TO_ODDS_LEAGUE_MAPPING),
        )

        self.assertEqual(result.odds_events, 1)
        self.assertEqual(result.matched_events, 0)

        self.assertEqual(result.missing_league_ids, [])
        self.assertEqual(result.failed_league_ids, [])

        self.assertEqual(
            result.failed_odds_sports,
            [failed_sport],
        )

        self.assertEqual(
            result.skipped_odds_sports,
            skipped_sports,
        )

        self.assertIsNone(result.error_message)

        requested_sports = [
            call.args[0]
            for call in self.mock_odds.get_odds.call_args_list
        ]

        self.assertEqual(
            requested_sports,
            [successful_sport, failed_sport],
        )

        self._assert_partial_storage()

        self.assertEqual(
            self._read_json("partial/odds.json"),
            self.odds_by_sport[successful_sport],
        )

        stats = self._read_json(
            "partial/collection_stats.json"
        )

        self.assertEqual(stats["status"], "PARTIAL")
        self.assertEqual(stats["odds_events"], 1)

        self.assertEqual(
            stats["successful_odds_sports"],
            [successful_sport],
        )

        self.assertEqual(
            stats["failed_odds_sports"],
            [failed_sport],
        )

        self.assertEqual(
            stats["skipped_odds_sports"],
            skipped_sports,
        )

    def test_missing_required_source_data(self):
        """PIT-003: Fail when required source data is missing."""
        self._configure_successful_collection()

        self.mock_odds.get_odds.side_effect = None
        self.mock_odds.get_odds.return_value = []

        exit_code, output = self._run_application()

        expected_events = len(
            SPORTSDB_TO_ODDS_LEAGUE_MAPPING
        )

        self.assertEqual(exit_code, 1, output)
        self.assertIn("Status: FAILED", output)

        self.assertIn(
            f"SportsDB matches: {expected_events}",
            output,
        )

        self.assertIn("Odds events: 0", output)
        self.assertIn("Matched events: 0", output)

        self.assertIn(
            "Error: Required data is missing "
            "from one or both sources.",
            output,
        )

        self.assertEqual(
            self.mock_sportsdb.get_matches.call_count,
            expected_events,
        )

        self.assertEqual(
            self.mock_odds.get_odds.call_count,
            expected_events,
        )

        self.assertEqual(self._list_json_files(), set())

        self.assertFalse(
            self.storage_directory.exists()
        )

    def test_invalid_data_rejected_during_processing(self):
        """PIT-006: Fail when validation rejects required data."""
        self._configure_successful_collection()

        for matches in self.matches_by_league.values():
            for match in matches:
                match["intHomeScore"] = "-1"

        result = self._run_pipeline()

        expected_events = len(
            SPORTSDB_TO_ODDS_LEAGUE_MAPPING
        )

        self.assertEqual(
            result.status,
            ExecutionStatus.FAILED,
            result.error_message,
        )

        self.assertEqual(int(result.status), 1)

        self.assertEqual(
            result.sportsdb_matches,
            expected_events,
        )

        self.assertEqual(
            result.odds_events,
            expected_events,
        )

        self.assertEqual(result.matched_events, 0)

        self.assertEqual(result.missing_league_ids, [])
        self.assertEqual(result.failed_league_ids, [])
        self.assertEqual(result.failed_odds_sports, [])
        self.assertEqual(result.skipped_odds_sports, [])

        self.assertEqual(
            result.error_message,
            "Pipeline execution failed during "
            "data processing: ValueError.",
        )

        self.assertEqual(
            self.mock_sportsdb.get_matches.call_count,
            expected_events,
        )

        self.assertEqual(
            self.mock_odds.get_odds.call_count,
            expected_events,
        )

        self.assertEqual(self._list_json_files(), set())

        self.assertFalse(
            self.storage_directory.exists()
        )

    def test_partial_execution_preserves_complete_data(self):
        """PIT-005: Preserve complete data after partial execution."""
        self._configure_successful_collection()

        first_result = self._run_pipeline()

        self.assertEqual(
            first_result.status,
            ExecutionStatus.SUCCESS,
            first_result.error_message,
        )

        complete_snapshot = self._snapshot_json_files()

        self.assertEqual(len(complete_snapshot), 21)

        self.assertFalse(
            (self.storage_directory / "partial").exists()
        )

        failed_league_id = "4331"
        changed_league_id = "4328"

        self.matches_by_league[changed_league_id][0][
            "idEvent"
        ] = "SPORTSDB_UPDATED_4328"

        changed_sport = SPORTSDB_TO_ODDS_LEAGUE_MAPPING[
            changed_league_id
        ]

        self.odds_by_sport[changed_sport][0][
            "id"
        ] = "ODDS_UPDATED_4328"

        def get_matches(league_id):
            if league_id == failed_league_id:
                raise CollectorNetworkError(
                    provider="SportsDB",
                    endpoint="eventsnextleague",
                    message="Simulated network failure.",
                )

            return self.matches_by_league[league_id]

        self.mock_sportsdb.get_matches.side_effect = (
            get_matches
        )

        second_result = self._run_pipeline()

        self.assertEqual(
            second_result.status,
            ExecutionStatus.PARTIAL,
            second_result.error_message,
        )

        self.assertEqual(int(second_result.status), 2)

        self.assertEqual(
            second_result.failed_league_ids,
            [failed_league_id],
        )

        self.assertEqual(
            second_result.sportsdb_matches,
            len(self.matches_by_league) - 1,
        )

        self.assertEqual(
            second_result.odds_events,
            len(self.odds_by_sport),
        )

        self.assertEqual(second_result.matched_events, 0)

        final_snapshot = self._snapshot_json_files()

        final_complete_snapshot = {
            relative_path: content
            for relative_path, content in final_snapshot.items()
            if not relative_path.startswith("partial/")
        }

        self.assertEqual(
            final_complete_snapshot,
            complete_snapshot,
        )

        expected_partial_files = {
            "partial/leagues.json",
            "partial/matches.json",
            "partial/odds.json",
            "partial/collection_stats.json",
        }

        self.assertEqual(
            set(final_snapshot),
            set(complete_snapshot) | expected_partial_files,
        )

        self.assertEqual(len(final_snapshot), 25)

        partial_matches = self._read_json(
            "partial/matches.json"
        )

        partial_odds = self._read_json(
            "partial/odds.json"
        )

        self.assertIn(
            "SPORTSDB_UPDATED_4328",
            [match["idEvent"] for match in partial_matches],
        )

        self.assertIn(
            "ODDS_UPDATED_4328",
            [event["id"] for event in partial_odds],
        )

        stats = self._read_json(
            "partial/collection_stats.json"
        )

        self.assertEqual(stats["status"], "PARTIAL")

        self.assertEqual(
            stats["failed_league_ids"],
            [failed_league_id],
        )

        self.assertEqual(
            self.mock_sportsdb_class.call_count,
            2,
        )

        self.assertEqual(
            self.mock_odds_class.call_count,
            2,
        )


if __name__ == "__main__":
    unittest.main()
