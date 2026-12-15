"""Unit tests for sports data pipeline orchestration."""

import unittest
from datetime import datetime, timezone
from unittest.mock import Mock, call, patch

import pandas as pd

from collectors.exceptions import (
    CollectorConfigurationError,
    CollectorError,
    QuotaExhaustedError,
)
from collectors.odds_collector import OddsCollector
from collectors.sportsdb_collector import SportsDBCollector
from config.settings import HttpConfig, StorageConfig
from pipeline.models import (
    CollectionResult,
    ExecutionStatus,
    PipelineResult,
    ProcessingResult,
)
from pipeline.orchestrator import (
    _assess_collection,
    _build_result,
    _collect_data,
    _collect_matches,
    _collect_odds,
    _process_data,
    _save_complete_data,
    _save_partial_data,
    _select_leagues,
    run_pipeline,
)


class TestLeagueSelection(unittest.TestCase):
    """Test configured league selection and missing league detection."""

    def setUp(self) -> None:
        """Configure isolated league mapping for each test."""
        self.test_mapping = {
            "4328": "soccer_epl",
            "4331": "soccer_germany_bundesliga",
        }

        self.epl = {
            "idLeague": "4328",
            "strLeague": "English Premier League",
        }

        self.bundesliga = {
            "idLeague": "4331",
            "strLeague": "German Bundesliga",
        }

        config_patcher = patch(
            "config.league_mapping.SPORTSDB_TO_ODDS_LEAGUE_MAPPING",
            self.test_mapping,
        )

        orchestrator_patcher = patch(
            "pipeline.orchestrator.SPORTSDB_TO_ODDS_LEAGUE_MAPPING",
            self.test_mapping,
        )

        config_patcher.start()
        self.addCleanup(config_patcher.stop)

        orchestrator_patcher.start()
        self.addCleanup(orchestrator_patcher.stop)

    def test_all_configured_leagues_available(self) -> None:
        """POT-013: Select all configured leagues in catalog order."""
        catalog = [self.bundesliga, self.epl]

        selected, missing = _select_leagues(catalog)

        self.assertEqual(selected, catalog)
        self.assertEqual(missing, [])

    def test_unconfigured_leagues_are_ignored(self) -> None:
        """POT-014: Ignore leagues outside the configured mapping."""
        unknown_league = {
            "idLeague": "99999",
            "strLeague": "Unknown League",
        }

        catalog = [
            self.epl,
            unknown_league,
            self.bundesliga,
        ]

        selected, missing = _select_leagues(catalog)

        self.assertEqual(
            selected,
            [self.epl, self.bundesliga],
        )
        self.assertEqual(missing, [])

    def test_duplicate_league_ids_are_removed(self) -> None:
        """POT-015: Keep only the first occurrence of each league ID."""
        duplicate_league = {
            "idLeague": "4328",
            "strLeague": "Duplicate Premier League",
        }

        catalog = [
            self.epl,
            duplicate_league,
            self.bundesliga,
        ]

        selected, missing = _select_leagues(catalog)

        self.assertEqual(
            selected,
            [self.epl, self.bundesliga],
        )
        self.assertEqual(missing, [])

    def test_missing_configured_leagues(self) -> None:
        """POT-016: Identify configured leagues absent from the catalog."""
        catalog = [self.epl]

        selected, missing = _select_leagues(catalog)

        self.assertEqual(selected, [self.epl])
        self.assertEqual(missing, ["4331"])

    def test_empty_league_catalog(self) -> None:
        """POT-017: Report all configured leagues as missing."""
        selected, missing = _select_leagues([])

        self.assertEqual(selected, [])
        self.assertEqual(missing, ["4328", "4331"])


class TestMatchCollection(unittest.TestCase):
    """Test SportsDB match collection and failure handling."""

    def setUp(self) -> None:
        """Prepare isolated collector and collection data."""
        self.collector = Mock(spec=SportsDBCollector)

        self.result = CollectionResult(
            leagues=[
                {"idLeague": "4328"},
                {"idLeague": "4331"},
            ],
        )

        self.epl_matches = [
            {"idEvent": "1001"},
            {"idEvent": "1002"},
        ]

        self.bundesliga_matches = [
            {"idEvent": "2001"},
        ]

        sleep_patcher = patch(
            "pipeline.orchestrator.time.sleep"
        )

        self.mock_sleep = sleep_patcher.start()
        self.addCleanup(sleep_patcher.stop)

    def test_all_match_requests_successful(self) -> None:
        """POT-018: Collect matches from all selected leagues."""
        self.collector.get_matches.side_effect = [
            self.epl_matches,
            self.bundesliga_matches,
        ]

        _collect_matches(self.collector, self.result)

        self.assertEqual(
            self.result.matches,
            self.epl_matches + self.bundesliga_matches,
        )
        self.assertEqual(
            self.result.successful_league_ids,
            ["4328", "4331"],
        )
        self.assertEqual(self.result.failed_league_ids, [])

        self.assertEqual(
            self.collector.get_matches.call_args_list,
            [call("4328"), call("4331")],
        )
        self.mock_sleep.assert_called_once_with(
            HttpConfig.REQUEST_DELAY
        )

    def test_match_collection_continues_after_failure(self) -> None:
        """POT-019: Continue collecting after a league request fails."""
        self.collector.get_matches.side_effect = [
            CollectorError(
                "SportsDB",
                "get_matches",
                "Simulated request failure.",
            ),
            self.bundesliga_matches,
        ]

        _collect_matches(self.collector, self.result)

        self.assertEqual(
            self.result.matches,
            self.bundesliga_matches,
        )
        self.assertEqual(
            self.result.successful_league_ids,
            ["4331"],
        )
        self.assertEqual(
            self.result.failed_league_ids,
            ["4328"],
        )

        self.assertEqual(
            self.collector.get_matches.call_args_list,
            [call("4328"), call("4331")],
        )
        self.mock_sleep.assert_called_once_with(
            HttpConfig.REQUEST_DELAY
        )

    def test_all_match_requests_fail(self) -> None:
        """POT-020: Record all failed league requests."""
        self.collector.get_matches.side_effect = CollectorError(
            "SportsDB",
            "get_matches",
            "Simulated request failure.",
        )

        _collect_matches(self.collector, self.result)

        self.assertEqual(self.result.matches, [])
        self.assertEqual(
            self.result.successful_league_ids,
            [],
        )
        self.assertEqual(
            self.result.failed_league_ids,
            ["4328", "4331"],
        )

        self.assertEqual(
            self.collector.get_matches.call_args_list,
            [call("4328"), call("4331")],
        )
        self.mock_sleep.assert_called_once_with(
            HttpConfig.REQUEST_DELAY
        )

    def test_empty_league_list(self) -> None:
        """POT-021: Skip collection when no leagues are selected."""
        self.result.leagues = []

        _collect_matches(self.collector, self.result)

        self.assertEqual(self.result.matches, [])
        self.assertEqual(
            self.result.successful_league_ids,
            [],
        )
        self.assertEqual(
            self.result.failed_league_ids,
            [],
        )

        self.collector.get_matches.assert_not_called()
        self.mock_sleep.assert_not_called()


class TestOddsCollection(unittest.TestCase):
    """Test odds collection and API quota protection."""

    def setUp(self) -> None:
        """Prepare isolated collector, mapping, and collection data."""
        self.collector = Mock(spec=OddsCollector)

        self.test_mapping = {
            "4328": "soccer_epl",
            "4331": "soccer_germany_bundesliga",
            "4332": "soccer_italy_serie_a",
        }

        self.result = CollectionResult(
            leagues=[
                {"idLeague": "4328"},
                {"idLeague": "4331"},
                {"idLeague": "4332"},
            ],
        )

        self.epl_odds = [
            {"id": "odds-1001"},
            {"id": "odds-1002"},
        ]

        self.bundesliga_odds = [
            {"id": "odds-2001"},
        ]

        self.serie_a_odds = [
            {"id": "odds-3001"},
        ]

        mapping_patcher = patch(
            "config.league_mapping.SPORTSDB_TO_ODDS_LEAGUE_MAPPING",
            self.test_mapping,
        )

        mapping_patcher.start()
        self.addCleanup(mapping_patcher.stop)

        sleep_patcher = patch(
            "pipeline.orchestrator.time.sleep"
        )

        self.mock_sleep = sleep_patcher.start()
        self.addCleanup(sleep_patcher.stop)

    def test_all_odds_requests_successful(self) -> None:
        """POT-022: Collect odds for all configured sport keys."""
        self.collector.get_odds.side_effect = [
            self.epl_odds,
            self.bundesliga_odds,
            self.serie_a_odds,
        ]

        _collect_odds(self.collector, self.result)

        self.assertEqual(
            self.result.odds,
            self.epl_odds
            + self.bundesliga_odds
            + self.serie_a_odds,
        )
        self.assertEqual(
            self.result.successful_odds_sports,
            [
                "soccer_epl",
                "soccer_germany_bundesliga",
                "soccer_italy_serie_a",
            ],
        )
        self.assertEqual(self.result.failed_odds_sports, [])
        self.assertEqual(self.result.skipped_odds_sports, [])

        self.assertEqual(
            self.collector.get_odds.call_args_list,
            [
                call("soccer_epl"),
                call("soccer_germany_bundesliga"),
                call("soccer_italy_serie_a"),
            ],
        )
        self.assertEqual(
            self.mock_sleep.call_args_list,
            [
                call(HttpConfig.REQUEST_DELAY),
                call(HttpConfig.REQUEST_DELAY),
            ],
        )

    def test_duplicate_sport_keys_are_removed(self) -> None:
        """POT-023: Request each unique sport key only once."""
        self.test_mapping["99998"] = "soccer_epl"

        self.result.leagues = [
            {"idLeague": "4328"},
            {"idLeague": "99998"},
            {"idLeague": "4331"},
        ]

        self.collector.get_odds.side_effect = [
            self.epl_odds,
            self.bundesliga_odds,
        ]

        _collect_odds(self.collector, self.result)

        self.assertEqual(
            self.result.odds,
            self.epl_odds + self.bundesliga_odds,
        )
        self.assertEqual(
            self.result.successful_odds_sports,
            ["soccer_epl", "soccer_germany_bundesliga"],
        )
        self.assertEqual(self.result.failed_odds_sports, [])
        self.assertEqual(self.result.skipped_odds_sports, [])

        self.assertEqual(
            self.collector.get_odds.call_args_list,
            [
                call("soccer_epl"),
                call("soccer_germany_bundesliga"),
            ],
        )
        self.mock_sleep.assert_called_once_with(
            HttpConfig.REQUEST_DELAY
        )

    def test_unsupported_leagues_are_ignored(self) -> None:
        """POT-024: Skip leagues without a configured sport key."""
        self.result.leagues = [
            {"idLeague": "99999"},
            {"idLeague": "4328"},
        ]

        self.collector.get_odds.return_value = self.epl_odds

        _collect_odds(self.collector, self.result)

        self.assertEqual(self.result.odds, self.epl_odds)
        self.assertEqual(
            self.result.successful_odds_sports,
            ["soccer_epl"],
        )
        self.assertEqual(self.result.failed_odds_sports, [])
        self.assertEqual(self.result.skipped_odds_sports, [])

        self.collector.get_odds.assert_called_once_with(
            "soccer_epl"
        )
        self.mock_sleep.assert_not_called()

    def test_odds_collection_continues_after_failure(self) -> None:
        """POT-025: Continue after a recoverable collector error."""
        self.collector.get_odds.side_effect = [
            self.epl_odds,
            CollectorError(
                "OddsAPI",
                "get_odds",
                "Simulated request failure.",
            ),
            self.serie_a_odds,
        ]

        _collect_odds(self.collector, self.result)

        self.assertEqual(
            self.result.odds,
            self.epl_odds + self.serie_a_odds,
        )
        self.assertEqual(
            self.result.successful_odds_sports,
            ["soccer_epl", "soccer_italy_serie_a"],
        )
        self.assertEqual(
            self.result.failed_odds_sports,
            ["soccer_germany_bundesliga"],
        )
        self.assertEqual(self.result.skipped_odds_sports, [])

        self.assertEqual(
            self.collector.get_odds.call_args_list,
            [
                call("soccer_epl"),
                call("soccer_germany_bundesliga"),
                call("soccer_italy_serie_a"),
            ],
        )
        self.assertEqual(
            self.mock_sleep.call_args_list,
            [
                call(HttpConfig.REQUEST_DELAY),
                call(HttpConfig.REQUEST_DELAY),
            ],
        )

    def test_quota_exhaustion_stops_collection(self) -> None:
        """POT-026: Stop further requests when quota is exhausted."""
        self.collector.get_odds.side_effect = [
            self.epl_odds,
            QuotaExhaustedError(
                "OddsAPI",
                "get_odds",
                "Simulated quota exhaustion.",
            ),
        ]

        _collect_odds(self.collector, self.result)

        self.assertEqual(self.result.odds, self.epl_odds)
        self.assertEqual(
            self.result.successful_odds_sports,
            ["soccer_epl"],
        )
        self.assertEqual(
            self.result.failed_odds_sports,
            ["soccer_germany_bundesliga"],
        )
        self.assertEqual(
            self.result.skipped_odds_sports,
            ["soccer_italy_serie_a"],
        )

        self.assertEqual(
            self.collector.get_odds.call_args_list,
            [
                call("soccer_epl"),
                call("soccer_germany_bundesliga"),
            ],
        )
        self.mock_sleep.assert_called_once_with(
            HttpConfig.REQUEST_DELAY
        )

    def test_empty_league_list(self) -> None:
        """POT-027: Skip odds collection without selected leagues."""
        self.result.leagues = []

        _collect_odds(self.collector, self.result)

        self.assertEqual(self.result.odds, [])
        self.assertEqual(self.result.successful_odds_sports, [])
        self.assertEqual(self.result.failed_odds_sports, [])
        self.assertEqual(self.result.skipped_odds_sports, [])

        self.collector.get_odds.assert_not_called()
        self.mock_sleep.assert_not_called()


class TestCollectionOrchestration(unittest.TestCase):
    """Test coordination of the data collection stages."""

    def setUp(self) -> None:
        """Prepare isolated collectors and orchestration dependencies."""
        self.sportsdb_collector = Mock(spec=SportsDBCollector)
        self.odds_collector = Mock(spec=OddsCollector)

        self.result = CollectionResult()

        self.epl = {"idLeague": "4328"}
        self.bundesliga = {"idLeague": "4331"}

        self.catalog = [
            self.epl,
            self.bundesliga,
        ]

        self.sportsdb_collector.get_leagues.return_value = (
            self.catalog
        )

        select_patcher = patch(
            "pipeline.orchestrator._select_leagues"
        )
        self.mock_select = select_patcher.start()
        self.addCleanup(select_patcher.stop)

        matches_patcher = patch(
            "pipeline.orchestrator._collect_matches"
        )
        self.mock_matches = matches_patcher.start()
        self.addCleanup(matches_patcher.stop)

        odds_patcher = patch(
            "pipeline.orchestrator._collect_odds"
        )
        self.mock_odds = odds_patcher.start()
        self.addCleanup(odds_patcher.stop)

        sleep_patcher = patch(
            "pipeline.orchestrator.time.sleep"
        )
        self.mock_sleep = sleep_patcher.start()
        self.addCleanup(sleep_patcher.stop)

        self.mock_select.return_value = (
            self.catalog,
            [],
        )

    def test_successful_collection_orchestration(self) -> None:
        """POT-028: Execute collection stages in the correct order."""
        execution_tracker = Mock()

        execution_tracker.attach_mock(
            self.sportsdb_collector.get_leagues,
            "get_leagues",
        )
        execution_tracker.attach_mock(
            self.mock_select,
            "select_leagues",
        )
        execution_tracker.attach_mock(
            self.mock_sleep,
            "sleep",
        )
        execution_tracker.attach_mock(
            self.mock_matches,
            "collect_matches",
        )
        execution_tracker.attach_mock(
            self.mock_odds,
            "collect_odds",
        )

        _collect_data(
            self.sportsdb_collector,
            self.odds_collector,
            self.result,
        )

        self.assertEqual(self.result.leagues, self.catalog)
        self.assertEqual(self.result.missing_league_ids, [])

        self.assertEqual(
            execution_tracker.mock_calls,
            [
                call.get_leagues(),
                call.select_leagues(self.catalog),
                call.sleep(HttpConfig.REQUEST_DELAY),
                call.collect_matches(
                    self.sportsdb_collector,
                    self.result,
                ),
                call.collect_odds(
                    self.odds_collector,
                    self.result,
                ),
            ],
        )

    def test_collection_continues_with_missing_leagues(self) -> None:
        """POT-029: Preserve missing league diagnostics and continue."""
        self.mock_select.return_value = (
            [self.epl],
            ["4331"],
        )

        _collect_data(
            self.sportsdb_collector,
            self.odds_collector,
            self.result,
        )

        self.assertEqual(self.result.leagues, [self.epl])
        self.assertEqual(
            self.result.missing_league_ids,
            ["4331"],
        )

        self.sportsdb_collector.get_leagues.assert_called_once_with()
        self.mock_select.assert_called_once_with(self.catalog)
        self.mock_sleep.assert_called_once_with(
            HttpConfig.REQUEST_DELAY
        )
        self.mock_matches.assert_called_once_with(
            self.sportsdb_collector,
            self.result,
        )
        self.mock_odds.assert_called_once_with(
            self.odds_collector,
            self.result,
        )

    def test_no_selected_leagues(self) -> None:
        """POT-030: Return early when no configured leagues are selected."""
        self.mock_select.return_value = (
            [],
            ["4328", "4331"],
        )

        _collect_data(
            self.sportsdb_collector,
            self.odds_collector,
            self.result,
        )

        self.assertEqual(self.result.leagues, [])
        self.assertEqual(
            self.result.missing_league_ids,
            ["4328", "4331"],
        )

        self.sportsdb_collector.get_leagues.assert_called_once_with()
        self.mock_select.assert_called_once_with(self.catalog)

        self.mock_sleep.assert_not_called()
        self.mock_matches.assert_not_called()
        self.mock_odds.assert_not_called()

    def test_league_catalog_failure_is_propagated(self) -> None:
        """POT-031: Propagate league catalog collection errors."""
        expected_error = CollectorError(
            "SportsDB",
            "get_leagues",
            "Simulated league catalog failure.",
        )

        self.sportsdb_collector.get_leagues.side_effect = (
            expected_error
        )

        with self.assertRaises(CollectorError) as context:
            _collect_data(
                self.sportsdb_collector,
                self.odds_collector,
                self.result,
            )

        self.assertIs(context.exception, expected_error)

        self.assertEqual(self.result.leagues, [])
        self.assertEqual(self.result.missing_league_ids, [])

        self.sportsdb_collector.get_leagues.assert_called_once_with()

        self.mock_select.assert_not_called()
        self.mock_sleep.assert_not_called()
        self.mock_matches.assert_not_called()
        self.mock_odds.assert_not_called()


class TestCollectionAssessment(unittest.TestCase):
    """Test collection status classification and decision priority."""

    def setUp(self) -> None:
        """Prepare complete collection data without diagnostics."""
        self.result = CollectionResult(
            matches=[
                {"idEvent": "1001"},
            ],
            odds=[
                {"id": "odds-1001"},
            ],
        )

    def test_complete_collection_is_successful(self) -> None:
        """POT-032: Return SUCCESS for complete collection data."""
        status = _assess_collection(self.result)

        self.assertEqual(status, ExecutionStatus.SUCCESS)

    def test_missing_required_source_data(self) -> None:
        """POT-033: Return FAILED when required source data is missing."""
        scenarios = [
            ("missing_matches", [], self.result.odds),
            ("missing_odds", self.result.matches, []),
            ("missing_both", [], []),
        ]

        for name, matches, odds in scenarios:
            with self.subTest(scenario=name):
                collection = CollectionResult(
                    matches=matches,
                    odds=odds,
                )

                status = _assess_collection(collection)

                self.assertEqual(
                    status,
                    ExecutionStatus.FAILED,
                )

    def test_missing_leagues_result_in_partial_status(self) -> None:
        """POT-034: Return PARTIAL when configured leagues are missing."""
        self.result.missing_league_ids = ["4331"]

        status = _assess_collection(self.result)

        self.assertEqual(status, ExecutionStatus.PARTIAL)

    def test_failed_match_requests_result_in_partial_status(self) -> None:
        """POT-035: Return PARTIAL when match requests fail."""
        self.result.failed_league_ids = ["4331"]

        status = _assess_collection(self.result)

        self.assertEqual(status, ExecutionStatus.PARTIAL)

    def test_failed_odds_requests_result_in_partial_status(self) -> None:
        """POT-036: Return PARTIAL when odds requests fail."""
        self.result.failed_odds_sports = [
            "soccer_germany_bundesliga",
        ]

        status = _assess_collection(self.result)

        self.assertEqual(status, ExecutionStatus.PARTIAL)

    def test_skipped_odds_requests_result_in_partial_status(self) -> None:
        """POT-037: Return PARTIAL when odds requests are skipped."""
        self.result.skipped_odds_sports = [
            "soccer_italy_serie_a",
        ]

        status = _assess_collection(self.result)

        self.assertEqual(status, ExecutionStatus.PARTIAL)

    def test_failed_status_takes_priority_over_partial(self) -> None:
        """POT-038: Prioritize missing required data over diagnostics."""
        scenarios = [
            ("missing_matches", [], self.result.odds),
            ("missing_odds", self.result.matches, []),
            ("missing_both", [], []),
        ]

        for name, matches, odds in scenarios:
            with self.subTest(scenario=name):
                collection = CollectionResult(
                    matches=matches,
                    odds=odds,
                    missing_league_ids=["4331"],
                    failed_league_ids=["4332"],
                    failed_odds_sports=[
                        "soccer_germany_bundesliga",
                    ],
                    skipped_odds_sports=[
                        "soccer_italy_serie_a",
                    ],
                )

                status = _assess_collection(collection)

                self.assertEqual(
                    status,
                    ExecutionStatus.FAILED,
                )


class TestProcessingOrchestration(unittest.TestCase):
    """Test coordination of the data processing stages."""

    def setUp(self) -> None:
        """Prepare isolated processing dependencies and test data."""
        self.collection = CollectionResult(
            matches=[{"idEvent": "1001"}],
            odds=[{"id": "odds-1001"}],
        )

        self.normalized_matches = pd.DataFrame(
            {"event_id": ["1001"]}
        )
        self.normalized_odds = pd.DataFrame(
            {"event_id": ["odds-1001"]}
        )

        self.matches_cleaning = Mock()
        self.matches_cleaning.accepted = (
            self.normalized_matches.copy()
        )

        self.odds_cleaning = Mock()
        self.odds_cleaning.accepted = (
            self.normalized_odds.copy()
        )

        self.matches_validation = Mock()
        self.matches_validation.accepted = (
            self.matches_cleaning.accepted.copy()
        )

        self.odds_validation = Mock()
        self.odds_validation.accepted = (
            self.odds_cleaning.accepted.copy()
        )

        self.event_matching = Mock()

        self.processing_dependencies = {
            "normalize_matches": self.normalized_matches,
            "normalize_odds": self.normalized_odds,
            "clean_matches": self.matches_cleaning,
            "clean_odds": self.odds_cleaning,
            "validate_matches": self.matches_validation,
            "validate_odds": self.odds_validation,
            "match_events": self.event_matching,
        }

        self.processing_mocks = {}
        self.execution_tracker = Mock()

        for name, return_value in (
            self.processing_dependencies.items()
        ):
            patcher = patch(
                f"pipeline.orchestrator.{name}",
                return_value=return_value,
            )

            dependency_mock = patcher.start()
            self.addCleanup(patcher.stop)

            self.processing_mocks[name] = dependency_mock

            self.execution_tracker.attach_mock(
                dependency_mock,
                name,
            )

    def test_successful_processing_orchestration(self) -> None:
        """POT-039: Execute processing stages in the correct order."""
        result = _process_data(self.collection)

        self.assertIsInstance(result, ProcessingResult)

        expected_calls = [
            call.normalize_matches(self.collection.matches),
            call.normalize_odds(self.collection.odds),
            call.clean_matches(self.normalized_matches),
            call.clean_odds(self.normalized_odds),
            call.validate_matches(
                self.matches_cleaning.accepted
            ),
            call.validate_odds(
                self.odds_cleaning.accepted
            ),
            call.match_events(
                self.matches_validation.accepted,
                self.odds_validation.accepted,
            ),
        ]

        self.assertEqual(
            len(self.execution_tracker.mock_calls),
            len(expected_calls),
        )

        for actual, expected in zip(
            self.execution_tracker.mock_calls,
            expected_calls,
        ):
            self.assertEqual(actual[0], expected[0])

            self.assertEqual(
                len(actual.args),
                len(expected.args),
            )

            for actual_arg, expected_arg in zip(
                actual.args,
                expected.args,
            ):
                self.assertIs(actual_arg, expected_arg)

            self.assertEqual(actual.kwargs, expected.kwargs)

    def test_processing_result_preserves_references(self) -> None:
        """POT-040: Preserve all processing result object references."""
        result = _process_data(self.collection)

        self.assertIsInstance(result, ProcessingResult)

        self.assertIs(
            result.normalized_matches,
            self.normalized_matches,
        )
        self.assertIs(
            result.normalized_odds,
            self.normalized_odds,
        )
        self.assertIs(
            result.matches_cleaning,
            self.matches_cleaning,
        )
        self.assertIs(
            result.odds_cleaning,
            self.odds_cleaning,
        )
        self.assertIs(
            result.matches_validation,
            self.matches_validation,
        )
        self.assertIs(
            result.odds_validation,
            self.odds_validation,
        )
        self.assertIs(
            result.event_matching,
            self.event_matching,
        )

    def test_empty_validated_matches_stop_processing(self) -> None:
        """POT-041: Reject empty validated match data."""
        self.matches_validation.accepted = pd.DataFrame()

        with self.assertRaises(ValueError) as context:
            _process_data(self.collection)

        self.assertEqual(
            str(context.exception),
            "Validated data is missing from a required source.",
        )

        self.processing_mocks[
            "validate_matches"
        ].assert_called_once()

        self.processing_mocks[
            "validate_odds"
        ].assert_called_once()

        self.processing_mocks[
            "match_events"
        ].assert_not_called()

    def test_empty_validated_odds_stop_processing(self) -> None:
        """POT-042: Reject empty validated odds data."""
        self.odds_validation.accepted = pd.DataFrame()

        with self.assertRaises(ValueError) as context:
            _process_data(self.collection)

        self.assertEqual(
            str(context.exception),
            "Validated data is missing from a required source.",
        )

        self.processing_mocks[
            "validate_matches"
        ].assert_called_once()

        self.processing_mocks[
            "validate_odds"
        ].assert_called_once()

        self.processing_mocks[
            "match_events"
        ].assert_not_called()

    def test_processing_dependency_errors_are_propagated(self) -> None:
        """POT-043: Propagate errors and stop subsequent stages."""
        dependency_names = list(self.processing_mocks)

        for index, name in enumerate(dependency_names):
            with self.subTest(dependency=name):
                self.execution_tracker.reset_mock(
                    side_effect=True
                )

                expected_error = RuntimeError(
                    f"Simulated {name} failure."
                )

                self.processing_mocks[name].side_effect = (
                    expected_error
                )

                with self.assertRaises(RuntimeError) as context:
                    _process_data(self.collection)

                self.assertIs(
                    context.exception,
                    expected_error,
                )

                actual_calls = [
                    recorded_call[0]
                    for recorded_call
                    in self.execution_tracker.mock_calls
                ]

                self.assertEqual(
                    actual_calls,
                    dependency_names[:index + 1],
                )


class TestStorageOrchestration(unittest.TestCase):
    """Test complete and partial data storage coordination."""

    def setUp(self) -> None:
        """Prepare storage dependencies and representative data."""
        self.collection = CollectionResult(
            leagues=[{"idLeague": "4328"}],
            matches=[{"idEvent": "1001"}],
            odds=[{"id": "odds-1001"}],
            missing_league_ids=["4331"],
            failed_league_ids=["4332"],
            failed_odds_sports=[
                "soccer_germany_bundesliga",
            ],
            skipped_odds_sports=[
                "soccer_italy_serie_a",
            ],
            successful_league_ids=["4328"],
            successful_odds_sports=["soccer_epl"],
        )

        self.processing = ProcessingResult(
            normalized_matches=pd.DataFrame(
                {"event_id": ["1001"]}
            ),
            normalized_odds=pd.DataFrame(
                {"event_id": ["odds-1001"]}
            ),
            matches_cleaning=Mock(),
            odds_cleaning=Mock(),
            matches_validation=Mock(),
            odds_validation=Mock(),
            event_matching=Mock(),
        )

        self.storage_dependencies = [
            "save_json",
            "save_normalized_data",
            "save_cleaning_results",
            "save_validation_results",
            "save_event_matching_results",
            "save_processing_stats",
        ]

        self.storage_mocks = {}
        self.execution_tracker = Mock()

        for name in self.storage_dependencies:
            patcher = patch(
                f"pipeline.orchestrator.{name}"
            )

            dependency_mock = patcher.start()
            self.addCleanup(patcher.stop)

            self.storage_mocks[name] = dependency_mock

            self.execution_tracker.attach_mock(
                dependency_mock,
                name,
            )

        self.partial_directory = (
            StorageConfig.DEFAULT_DIRECTORY / "partial"
        )

    def test_complete_data_storage(self) -> None:
        """POT-044: Save complete data in the correct order."""
        _save_complete_data(
            self.collection,
            self.processing,
        )

        expected_calls = [
            call.save_json(
                self.collection.leagues,
                "leagues.json",
            ),
            call.save_json(
                self.collection.matches,
                "matches.json",
            ),
            call.save_json(
                self.collection.odds,
                "odds.json",
            ),
            call.save_normalized_data(
                self.processing.normalized_matches,
                self.processing.normalized_odds,
            ),
            call.save_cleaning_results(
                self.processing.matches_cleaning,
                self.processing.odds_cleaning,
            ),
            call.save_validation_results(
                self.processing.matches_validation,
                self.processing.odds_validation,
            ),
            call.save_event_matching_results(
                self.processing.event_matching,
            ),
            call.save_processing_stats(
                self.processing.matches_cleaning,
                self.processing.odds_cleaning,
                self.processing.matches_validation,
                self.processing.odds_validation,
                self.processing.event_matching,
            ),
        ]

        self.assertEqual(
            len(self.execution_tracker.mock_calls),
            len(expected_calls),
        )

        for actual, expected in zip(
            self.execution_tracker.mock_calls,
            expected_calls,
        ):
            self.assertEqual(actual[0], expected[0])

            self.assertEqual(
                len(actual.args),
                len(expected.args),
            )

            for actual_arg, expected_arg in zip(
                actual.args,
                expected.args,
            ):
                if isinstance(expected_arg, pd.DataFrame):
                    self.assertIs(
                        actual_arg,
                        expected_arg,
                    )
                else:
                    self.assertEqual(
                        actual_arg,
                        expected_arg,
                    )

            self.assertEqual(
                actual.kwargs,
                expected.kwargs,
            )

    def test_partial_data_storage_is_isolated(self) -> None:
        """POT-045: Save partial data only in the partial directory."""
        _save_partial_data(self.collection)

        save_json_mock = self.storage_mocks["save_json"]

        self.assertEqual(save_json_mock.call_count, 4)

        self.assertEqual(
            save_json_mock.call_args_list[:3],
            [
                call(
                    self.collection.leagues,
                    "leagues.json",
                    directory=self.partial_directory,
                ),
                call(
                    self.collection.matches,
                    "matches.json",
                    directory=self.partial_directory,
                ),
                call(
                    self.collection.odds,
                    "odds.json",
                    directory=self.partial_directory,
                ),
            ],
        )

        stats_call = save_json_mock.call_args_list[3]

        self.assertEqual(
            stats_call.args[1],
            "collection_stats.json",
        )

        self.assertEqual(
            stats_call.kwargs,
            {"directory": self.partial_directory},
        )

        for name in self.storage_dependencies[1:]:
            self.storage_mocks[name].assert_not_called()

    def test_partial_collection_statistics(self) -> None:
        """POT-046: Save accurate partial collection diagnostics."""
        fixed_time = datetime(
            2026,
            12,
            15,
            20,
            0,
            0,
            tzinfo=timezone.utc,
        )

        with patch(
            "pipeline.orchestrator.datetime"
        ) as mock_datetime:
            mock_datetime.now.return_value = fixed_time

            _save_partial_data(self.collection)

            mock_datetime.now.assert_called_once_with(
                timezone.utc
            )

        stats_call = self.storage_mocks[
            "save_json"
        ].call_args_list[3]

        expected_stats = {
            "status": "PARTIAL",
            "generated_at": fixed_time.isoformat(),
            "sportsdb_matches": 1,
            "odds_events": 1,
            "missing_league_ids": ["4331"],
            "failed_league_ids": ["4332"],
            "failed_odds_sports": [
                "soccer_germany_bundesliga",
            ],
            "skipped_odds_sports": [
                "soccer_italy_serie_a",
            ],
            "successful_league_ids": ["4328"],
            "successful_odds_sports": ["soccer_epl"],
        }

        self.assertEqual(
            stats_call.args[0],
            expected_stats,
        )

        self.assertEqual(
            stats_call.args[1],
            "collection_stats.json",
        )

        self.assertEqual(
            stats_call.kwargs,
            {"directory": self.partial_directory},
        )

    def test_complete_storage_errors_are_propagated(self) -> None:
        """POT-047: Propagate complete storage errors and stop."""
        expected_sequence = [
            "save_json",
            "save_json",
            "save_json",
            "save_normalized_data",
            "save_cleaning_results",
            "save_validation_results",
            "save_event_matching_results",
            "save_processing_stats",
        ]

        for index, name in enumerate(expected_sequence):
            with self.subTest(operation=index, dependency=name):
                self.execution_tracker.reset_mock(
                    side_effect=True
                )

                expected_error = OSError(
                    f"Simulated storage failure: {name}."
                )

                if name == "save_json":
                    self.storage_mocks[name].side_effect = (
                        [None] * index + [expected_error]
                    )
                else:
                    self.storage_mocks[name].side_effect = (
                        expected_error
                    )

                with self.assertRaises(OSError) as context:
                    _save_complete_data(
                        self.collection,
                        self.processing,
                    )

                self.assertIs(
                    context.exception,
                    expected_error,
                )

                actual_calls = [
                    recorded_call[0]
                    for recorded_call
                    in self.execution_tracker.mock_calls
                ]

                self.assertEqual(
                    actual_calls,
                    expected_sequence[:index + 1],
                )

    def test_partial_storage_errors_are_propagated(self) -> None:
        """POT-048: Propagate partial storage errors and stop."""
        save_json_mock = self.storage_mocks["save_json"]

        expected_filenames = [
            "leagues.json",
            "matches.json",
            "odds.json",
            "collection_stats.json",
        ]

        for index, filename in enumerate(expected_filenames):
            with self.subTest(filename=filename):
                self.execution_tracker.reset_mock(
                    side_effect=True
                )

                expected_error = OSError(
                    f"Simulated storage failure: {filename}."
                )

                save_json_mock.side_effect = (
                    [None] * index + [expected_error]
                )

                with self.assertRaises(OSError) as context:
                    _save_partial_data(self.collection)

                self.assertIs(
                    context.exception,
                    expected_error,
                )

                actual_filenames = [
                    recorded_call.args[1]
                    for recorded_call
                    in save_json_mock.call_args_list
                ]

                self.assertEqual(
                    actual_filenames,
                    expected_filenames[:index + 1],
                )

                for recorded_call in (
                    save_json_mock.call_args_list
                ):
                    self.assertEqual(
                        recorded_call.kwargs,
                        {"directory": self.partial_directory},
                    )

                for name in self.storage_dependencies[1:]:
                    self.storage_mocks[
                        name
                    ].assert_not_called()


class TestPipelineResultBuilder(unittest.TestCase):
    """Test construction of the final pipeline execution result."""

    def setUp(self) -> None:
        """Prepare execution timestamps and representative data."""
        self.started_at = datetime(
            2026,
            12,
            15,
            20,
            0,
            0,
            tzinfo=timezone.utc,
        )

        self.finished_at = datetime(
            2026,
            12,
            15,
            20,
            0,
            15,
            tzinfo=timezone.utc,
        )

        self.collection = CollectionResult(
            matches=[
                {"idEvent": "1001"},
                {"idEvent": "1002"},
                {"idEvent": "1003"},
            ],
            odds=[
                {"id": "odds-1001"},
                {"id": "odds-1002"},
            ],
        )

        self.processing = Mock(spec=ProcessingResult)
        self.processing.event_matching = Mock()
        self.processing.event_matching.stats.matched_events = 2

        datetime_patcher = patch(
            "pipeline.orchestrator.datetime"
        )

        self.mock_datetime = datetime_patcher.start()
        self.addCleanup(datetime_patcher.stop)

        self.mock_datetime.now.return_value = (
            self.finished_at
        )

    def test_successful_pipeline_result(self) -> None:
        """POT-049: Build a successful result with execution metrics."""
        result = _build_result(
            status=ExecutionStatus.SUCCESS,
            started_at=self.started_at,
            collection=self.collection,
            processing=self.processing,
        )

        self.assertIsInstance(result, PipelineResult)

        self.assertEqual(
            result.status,
            ExecutionStatus.SUCCESS,
        )
        self.assertEqual(result.started_at, self.started_at)
        self.assertEqual(result.finished_at, self.finished_at)
        self.assertEqual(result.sportsdb_matches, 3)
        self.assertEqual(result.odds_events, 2)
        self.assertEqual(result.matched_events, 2)
        self.assertEqual(result.duration_seconds, 15.0)
        self.assertIsNone(result.error_message)

        self.mock_datetime.now.assert_called_once_with(
            timezone.utc
        )

    def test_result_without_processing(self) -> None:
        """POT-050: Report zero matched events without processing."""
        for status in (
            ExecutionStatus.PARTIAL,
            ExecutionStatus.FAILED,
        ):
            with self.subTest(status=status):
                result = _build_result(
                    status=status,
                    started_at=self.started_at,
                    collection=self.collection,
                )

                self.assertEqual(result.status, status)
                self.assertEqual(result.sportsdb_matches, 3)
                self.assertEqual(result.odds_events, 2)
                self.assertEqual(result.matched_events, 0)
                self.assertEqual(result.duration_seconds, 15.0)
                self.assertIsNone(result.error_message)

    def test_collection_diagnostics_are_preserved(self) -> None:
        """POT-051: Preserve collection diagnostic information."""
        self.collection.missing_league_ids = ["4331"]
        self.collection.failed_league_ids = ["4332"]

        self.collection.failed_odds_sports = [
            "soccer_germany_bundesliga",
        ]

        self.collection.skipped_odds_sports = [
            "soccer_italy_serie_a",
        ]

        result = _build_result(
            status=ExecutionStatus.PARTIAL,
            started_at=self.started_at,
            collection=self.collection,
        )

        self.assertEqual(
            result.missing_league_ids,
            ["4331"],
        )
        self.assertEqual(
            result.failed_league_ids,
            ["4332"],
        )
        self.assertEqual(
            result.failed_odds_sports,
            ["soccer_germany_bundesliga"],
        )
        self.assertEqual(
            result.skipped_odds_sports,
            ["soccer_italy_serie_a"],
        )

    def test_failed_result_preserves_available_metrics(self) -> None:
        """POT-052: Preserve errors and available execution metrics."""
        error_message = "Simulated pipeline failure."

        for processing, expected_matches in (
            (None, 0),
            (self.processing, 2),
        ):
            with self.subTest(
                processing_available=processing is not None
            ):
                result = _build_result(
                    status=ExecutionStatus.FAILED,
                    started_at=self.started_at,
                    collection=self.collection,
                    processing=processing,
                    error_message=error_message,
                )

                self.assertEqual(
                    result.status,
                    ExecutionStatus.FAILED,
                )
                self.assertEqual(
                    result.error_message,
                    error_message,
                )
                self.assertEqual(result.sportsdb_matches, 3)
                self.assertEqual(result.odds_events, 2)
                self.assertEqual(
                    result.matched_events,
                    expected_matches,
                )
                self.assertEqual(result.duration_seconds, 15.0)


class TestPipelineExecution(unittest.TestCase):
    """Test pipeline execution paths and exception handling."""

    def setUp(self) -> None:
        """Prepare isolated pipeline dependencies."""
        self.dependencies = [
            "SportsDBCollector",
            "OddsCollector",
            "_collect_data",
            "_assess_collection",
            "_process_data",
            "_save_complete_data",
            "_save_partial_data",
        ]

        self.dependency_mocks = {}
        self.execution_tracker = Mock()

        for name in self.dependencies:
            patcher = patch(
                f"pipeline.orchestrator.{name}"
            )

            dependency_mock = patcher.start()
            self.addCleanup(patcher.stop)

            self.dependency_mocks[name] = dependency_mock

            self.execution_tracker.attach_mock(
                dependency_mock,
                name,
            )

        self.sportsdb_collector = self.dependency_mocks[
            "SportsDBCollector"
        ].return_value

        self.odds_collector = self.dependency_mocks[
            "OddsCollector"
        ].return_value

        self.processing = Mock(spec=ProcessingResult)
        self.processing.event_matching = Mock()
        self.processing.event_matching.stats.matched_events = 2

        self.dependency_mocks[
            "_collect_data"
        ].side_effect = self._populate_collection

        self.dependency_mocks[
            "_assess_collection"
        ].return_value = ExecutionStatus.SUCCESS

        self.dependency_mocks[
            "_process_data"
        ].return_value = self.processing

        self.started_at = datetime(
            2026, 12, 15, 20, 0, 0,
            tzinfo=timezone.utc,
        )

        self.finished_at = datetime(
            2026, 12, 15, 20, 0, 15,
            tzinfo=timezone.utc,
        )

        datetime_patcher = patch(
            "pipeline.orchestrator.datetime"
        )

        self.mock_datetime = datetime_patcher.start()
        self.addCleanup(datetime_patcher.stop)

        self.mock_datetime.now.side_effect = [
            self.started_at,
            self.finished_at,
        ]

    def _populate_collection(
        self,
        sportsdb_collector: SportsDBCollector,
        odds_collector: OddsCollector,
        collection: CollectionResult,
    ) -> None:
        """Populate representative collection data."""
        collection.leagues = [
            {"idLeague": "4328"},
        ]

        collection.matches = [
            {"idEvent": "1001"},
            {"idEvent": "1002"},
            {"idEvent": "1003"},
        ]

        collection.odds = [
            {"id": "odds-1001"},
            {"id": "odds-1002"},
        ]

        collection.successful_league_ids = ["4328"]
        collection.successful_odds_sports = ["soccer_epl"]

    def _assert_execution_sequence(
        self,
        expected_sequence: list[str],
    ) -> None:
        """Verify executed dependencies and their order."""
        actual_sequence = [
            recorded_call[0]
            for recorded_call
            in self.execution_tracker.mock_calls
        ]

        self.assertEqual(
            actual_sequence,
            expected_sequence,
        )

    def _assert_execution_result(
        self,
        result: PipelineResult,
        status: ExecutionStatus,
        sportsdb_matches: int,
        odds_events: int,
        matched_events: int,
        error_message: str | None = None,
    ) -> None:
        """Verify common pipeline execution result fields."""
        self.assertIsInstance(result, PipelineResult)
        self.assertEqual(result.status, status)
        self.assertEqual(result.started_at, self.started_at)
        self.assertEqual(result.finished_at, self.finished_at)
        self.assertEqual(result.duration_seconds, 15.0)

        self.assertEqual(
            result.sportsdb_matches,
            sportsdb_matches,
        )
        self.assertEqual(result.odds_events, odds_events)
        self.assertEqual(result.matched_events, matched_events)
        self.assertEqual(result.error_message, error_message)

        self.assertEqual(
            self.mock_datetime.now.call_args_list,
            [
                call(timezone.utc),
                call(timezone.utc),
            ],
        )

    def test_successful_pipeline_execution(self) -> None:
        """POT-001: Execute all required pipeline stages."""
        result = run_pipeline()

        self._assert_execution_result(
            result,
            ExecutionStatus.SUCCESS,
            3,
            2,
            2,
        )

        self._assert_execution_sequence([
            "SportsDBCollector",
            "OddsCollector",
            "_collect_data",
            "_assess_collection",
            "_process_data",
            "_save_complete_data",
        ])

        collection = self.dependency_mocks[
            "_collect_data"
        ].call_args.args[2]

        self.assertIsInstance(collection, CollectionResult)

        self.dependency_mocks[
            "_collect_data"
        ].assert_called_once_with(
            self.sportsdb_collector,
            self.odds_collector,
            collection,
        )

        self.dependency_mocks[
            "_assess_collection"
        ].assert_called_once_with(collection)

        self.dependency_mocks[
            "_process_data"
        ].assert_called_once_with(collection)

        self.dependency_mocks[
            "_save_complete_data"
        ].assert_called_once_with(
            collection,
            self.processing,
        )

        self.dependency_mocks[
            "_save_partial_data"
        ].assert_not_called()

    def test_partial_pipeline_execution(self) -> None:
        """POT-002: Save partial data without processing."""

        def populate_partial_collection(
            sportsdb_collector,
            odds_collector,
            collection,
        ):
            self._populate_collection(
                sportsdb_collector,
                odds_collector,
                collection,
            )

            collection.missing_league_ids = ["4331"]
            collection.failed_odds_sports = [
                "soccer_germany_bundesliga",
            ]

        self.dependency_mocks[
            "_collect_data"
        ].side_effect = populate_partial_collection

        self.dependency_mocks[
            "_assess_collection"
        ].return_value = ExecutionStatus.PARTIAL

        result = run_pipeline()

        self._assert_execution_result(
            result,
            ExecutionStatus.PARTIAL,
            3,
            2,
            0,
        )

        self.assertEqual(
            result.missing_league_ids,
            ["4331"],
        )

        self.assertEqual(
            result.failed_odds_sports,
            ["soccer_germany_bundesliga"],
        )

        self._assert_execution_sequence([
            "SportsDBCollector",
            "OddsCollector",
            "_collect_data",
            "_assess_collection",
            "_save_partial_data",
        ])

        collection = self.dependency_mocks[
            "_collect_data"
        ].call_args.args[2]

        self.dependency_mocks[
            "_save_partial_data"
        ].assert_called_once_with(collection)

        self.dependency_mocks[
            "_process_data"
        ].assert_not_called()

        self.dependency_mocks[
            "_save_complete_data"
        ].assert_not_called()

    def test_missing_required_source_data(self) -> None:
        """POT-003: Stop when required source data is missing."""

        def populate_incomplete_collection(
            sportsdb_collector,
            odds_collector,
            collection,
        ):
            self._populate_collection(
                sportsdb_collector,
                odds_collector,
                collection,
            )

            collection.odds = []

        self.dependency_mocks[
            "_collect_data"
        ].side_effect = populate_incomplete_collection

        self.dependency_mocks[
            "_assess_collection"
        ].return_value = ExecutionStatus.FAILED

        result = run_pipeline()

        self._assert_execution_result(
            result,
            ExecutionStatus.FAILED,
            3,
            0,
            0,
            "Required data is missing from one or both sources.",
        )

        self._assert_execution_sequence([
            "SportsDBCollector",
            "OddsCollector",
            "_collect_data",
            "_assess_collection",
        ])

    def test_collector_configuration_error(self) -> None:
        """POT-004: Handle collector configuration errors."""
        expected_error = CollectorConfigurationError(
            "OddsAPI",
            "initialization",
            "Simulated invalid API configuration.",
        )

        self.dependency_mocks[
            "OddsCollector"
        ].side_effect = expected_error

        result = run_pipeline()

        self._assert_execution_result(
            result,
            ExecutionStatus.FAILED,
            0,
            0,
            0,
            str(expected_error),
        )

        self._assert_execution_sequence([
            "SportsDBCollector",
            "OddsCollector",
        ])

    def test_collector_request_error(self) -> None:
        """POT-005: Handle collector request errors."""
        expected_error = CollectorError(
            "SportsDB",
            "get_leagues",
            "Simulated request failure.",
        )

        self.dependency_mocks[
            "_collect_data"
        ].side_effect = expected_error

        result = run_pipeline()

        self._assert_execution_result(
            result,
            ExecutionStatus.FAILED,
            0,
            0,
            0,
            str(expected_error),
        )

        self._assert_execution_sequence([
            "SportsDBCollector",
            "OddsCollector",
            "_collect_data",
        ])

    def test_unexpected_initialization_error(self) -> None:
        """POT-006: Identify unexpected initialization failures."""
        self.dependency_mocks[
            "SportsDBCollector"
        ].side_effect = RuntimeError(
            "Simulated initialization failure."
        )

        result = run_pipeline()

        self._assert_execution_result(
            result,
            ExecutionStatus.FAILED,
            0,
            0,
            0,
            "Pipeline execution failed during "
            "collector initialization: RuntimeError.",
        )

        self._assert_execution_sequence([
            "SportsDBCollector",
        ])

    def test_unexpected_collection_error(self) -> None:
        """POT-007: Identify unexpected collection failures."""
        self.dependency_mocks[
            "_collect_data"
        ].side_effect = RuntimeError(
            "Simulated collection failure."
        )

        result = run_pipeline()

        self._assert_execution_result(
            result,
            ExecutionStatus.FAILED,
            0,
            0,
            0,
            "Pipeline execution failed during "
            "data collection: RuntimeError.",
        )

        self._assert_execution_sequence([
            "SportsDBCollector",
            "OddsCollector",
            "_collect_data",
        ])

    def test_collection_assessment_error(self) -> None:
        """POT-008: Identify collection assessment failures."""
        self.dependency_mocks[
            "_assess_collection"
        ].side_effect = ValueError(
            "Simulated assessment failure."
        )

        result = run_pipeline()

        self._assert_execution_result(
            result,
            ExecutionStatus.FAILED,
            3,
            2,
            0,
            "Pipeline execution failed during "
            "collection assessment: ValueError.",
        )

        self._assert_execution_sequence([
            "SportsDBCollector",
            "OddsCollector",
            "_collect_data",
            "_assess_collection",
        ])

    def test_processing_error(self) -> None:
        """POT-009: Stop execution when processing fails."""
        self.dependency_mocks[
            "_process_data"
        ].side_effect = ValueError(
            "Simulated processing failure."
        )

        result = run_pipeline()

        self._assert_execution_result(
            result,
            ExecutionStatus.FAILED,
            3,
            2,
            0,
            "Pipeline execution failed during "
            "data processing: ValueError.",
        )

        self._assert_execution_sequence([
            "SportsDBCollector",
            "OddsCollector",
            "_collect_data",
            "_assess_collection",
            "_process_data",
        ])

    def test_complete_storage_error(self) -> None:
        """POT-010: Preserve processing metrics after storage failure."""
        self.dependency_mocks[
            "_save_complete_data"
        ].side_effect = OSError(
            "Simulated complete storage failure."
        )

        result = run_pipeline()

        self._assert_execution_result(
            result,
            ExecutionStatus.FAILED,
            3,
            2,
            2,
            "Pipeline execution failed during "
            "complete data storage: OSError.",
        )

        self._assert_execution_sequence([
            "SportsDBCollector",
            "OddsCollector",
            "_collect_data",
            "_assess_collection",
            "_process_data",
            "_save_complete_data",
        ])

    def test_partial_storage_error(self) -> None:
        """POT-011: Report failure when partial storage fails."""
        self.dependency_mocks[
            "_assess_collection"
        ].return_value = ExecutionStatus.PARTIAL

        self.dependency_mocks[
            "_save_partial_data"
        ].side_effect = OSError(
            "Simulated partial storage failure."
        )

        result = run_pipeline()

        self._assert_execution_result(
            result,
            ExecutionStatus.FAILED,
            3,
            2,
            0,
            "Pipeline execution failed during "
            "partial data storage: OSError.",
        )

        self._assert_execution_sequence([
            "SportsDBCollector",
            "OddsCollector",
            "_collect_data",
            "_assess_collection",
            "_save_partial_data",
        ])

    def test_sensitive_exception_message_is_not_exposed(
        self,
    ) -> None:
        """POT-012: Prevent unexpected error message disclosure."""
        sensitive_value = "SIMULATED_SECRET_API_KEY"

        self.dependency_mocks[
            "_collect_data"
        ].side_effect = RuntimeError(
            f"Request failed with api_key={sensitive_value}"
        )

        result = run_pipeline()

        self._assert_execution_result(
            result,
            ExecutionStatus.FAILED,
            0,
            0,
            0,
            "Pipeline execution failed during "
            "data collection: RuntimeError.",
        )

        self.assertNotIn(
            sensitive_value,
            result.error_message,
        )

        self._assert_execution_sequence([
            "SportsDBCollector",
            "OddsCollector",
            "_collect_data",
        ])
