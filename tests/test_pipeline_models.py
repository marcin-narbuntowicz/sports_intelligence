"""Unit tests for pipeline execution models."""

import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pandas as pd

from pipeline.models import (
    CollectionResult,
    ExecutionStatus,
    PipelineResult,
    ProcessingResult,
)
from processing.data_cleaning import CleaningResult
from processing.data_quality import ValidationResult
from processing.event_matcher import EventMatchingResult


class TestExecutionStatus(unittest.TestCase):
    """Test pipeline execution status definitions."""

    def test_execution_status_values(self):
        """PMT-001: Verify all execution status values."""
        self.assertEqual(ExecutionStatus.SUCCESS.value, 0)
        self.assertEqual(ExecutionStatus.FAILED.value, 1)
        self.assertEqual(ExecutionStatus.PARTIAL.value, 2)

    def test_execution_status_integer_conversion(self):
        """PMT-002: Verify conversion to integer exit codes."""
        self.assertEqual(int(ExecutionStatus.SUCCESS), 0)
        self.assertEqual(int(ExecutionStatus.FAILED), 1)
        self.assertEqual(int(ExecutionStatus.PARTIAL), 2)


class TestCollectionResult(unittest.TestCase):
    """Test raw collection results and diagnostics."""

    def test_default_collection_values(self):
        """PMT-003: Verify default values for all collection fields."""
        result = CollectionResult()

        self.assertEqual(result.leagues, [])
        self.assertEqual(result.matches, [])
        self.assertEqual(result.odds, [])
        self.assertEqual(result.missing_league_ids, [])
        self.assertEqual(result.failed_league_ids, [])
        self.assertEqual(result.failed_odds_sports, [])
        self.assertEqual(result.skipped_odds_sports, [])
        self.assertEqual(result.successful_league_ids, [])
        self.assertEqual(result.successful_odds_sports, [])

    def test_independent_collection_lists(self):
        """PMT-004: Verify independent mutable defaults."""
        first = CollectionResult()
        second = CollectionResult()

        fields = (
            "leagues",
            "matches",
            "odds",
            "missing_league_ids",
            "failed_league_ids",
            "failed_odds_sports",
            "skipped_odds_sports",
            "successful_league_ids",
            "successful_odds_sports",
        )

        for field_name in fields:
            with self.subTest(field=field_name):
                first_list = getattr(first, field_name)
                second_list = getattr(second, field_name)

                self.assertIsNot(first_list, second_list)

                value = (
                    {"id": "test"}
                    if field_name in ("leagues", "matches", "odds")
                    else "test"
                )

                first_list.append(value)

                self.assertEqual(first_list, [value])
                self.assertEqual(second_list, [])

    def test_explicit_collection_initialization(self):
        """PMT-005: Verify explicitly provided collection values."""
        result = CollectionResult(
            leagues=[{"idLeague": "4328"}],
            matches=[{"idEvent": "12345"}],
            odds=[{"id": "odds-event-1"}],
            missing_league_ids=["4329"],
            failed_league_ids=["4330"],
            failed_odds_sports=["soccer_germany_bundesliga"],
            skipped_odds_sports=["soccer_italy_serie_a"],
            successful_league_ids=["4328"],
            successful_odds_sports=["soccer_epl"],
        )

        self.assertEqual(result.leagues, [{"idLeague": "4328"}])
        self.assertEqual(result.matches, [{"idEvent": "12345"}])
        self.assertEqual(result.odds, [{"id": "odds-event-1"}])
        self.assertEqual(result.missing_league_ids, ["4329"])
        self.assertEqual(result.failed_league_ids, ["4330"])
        self.assertEqual(
            result.failed_odds_sports,
            ["soccer_germany_bundesliga"],
        )
        self.assertEqual(
            result.skipped_odds_sports,
            ["soccer_italy_serie_a"],
        )
        self.assertEqual(result.successful_league_ids, ["4328"])
        self.assertEqual(result.successful_odds_sports, ["soccer_epl"])


class TestProcessingResult(unittest.TestCase):
    """Test data processing result models."""

    def setUp(self):
        """Create isolated processing objects for each test."""
        self.normalized_matches = pd.DataFrame(
            {"event_id": ["12345"]}
        )
        self.normalized_odds = pd.DataFrame(
            {"event_id": ["odds-event-1"]}
        )

        self.matches_cleaning = Mock(spec=CleaningResult)
        self.odds_cleaning = Mock(spec=CleaningResult)

        self.matches_validation = Mock(spec=ValidationResult)
        self.odds_validation = Mock(spec=ValidationResult)

        self.event_matching = Mock(spec=EventMatchingResult)

        self.arguments = {
            "normalized_matches": self.normalized_matches,
            "normalized_odds": self.normalized_odds,
            "matches_cleaning": self.matches_cleaning,
            "odds_cleaning": self.odds_cleaning,
            "matches_validation": self.matches_validation,
            "odds_validation": self.odds_validation,
            "event_matching": self.event_matching,
        }

    def test_processing_result_initialization(self):
        """PMT-006: Verify initialization of all processing fields."""
        result = ProcessingResult(**self.arguments)

        self.assertIsInstance(result, ProcessingResult)

        pd.testing.assert_frame_equal(
            result.normalized_matches,
            self.normalized_matches,
        )
        pd.testing.assert_frame_equal(
            result.normalized_odds,
            self.normalized_odds,
        )

        self.assertIsInstance(result.matches_cleaning, CleaningResult)
        self.assertIsInstance(result.odds_cleaning, CleaningResult)
        self.assertIsInstance(result.matches_validation, ValidationResult)
        self.assertIsInstance(result.odds_validation, ValidationResult)
        self.assertIsInstance(result.event_matching, EventMatchingResult)

    def test_processing_result_object_references(self):
        """PMT-007: Verify that original object references are preserved."""
        result = ProcessingResult(**self.arguments)

        for field_name, expected_object in self.arguments.items():
            with self.subTest(field=field_name):
                self.assertIs(
                    getattr(result, field_name),
                    expected_object,
                )

    def test_required_processing_arguments(self):
        """PMT-008: Verify that every processing argument is required."""
        for field_name in self.arguments:
            with self.subTest(missing_argument=field_name):
                incomplete_arguments = self.arguments.copy()
                del incomplete_arguments[field_name]

                with self.assertRaises(TypeError):
                    ProcessingResult(**incomplete_arguments)


class TestPipelineResult(unittest.TestCase):
    """Test final pipeline execution results."""

    def setUp(self):
        """Create deterministic execution timestamps."""
        self.started_at = datetime(
            2026, 12, 15, 12, 0, 0, tzinfo=timezone.utc
        )
        self.finished_at = self.started_at + timedelta(seconds=30)

        self.arguments = {
            "status": ExecutionStatus.SUCCESS,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
        }

    def test_default_pipeline_result_values(self):
        """PMT-009: Verify default pipeline result values."""
        result = PipelineResult(**self.arguments)

        self.assertEqual(result.status, ExecutionStatus.SUCCESS)
        self.assertEqual(result.started_at, self.started_at)
        self.assertEqual(result.finished_at, self.finished_at)

        self.assertEqual(result.sportsdb_matches, 0)
        self.assertEqual(result.odds_events, 0)
        self.assertEqual(result.matched_events, 0)

        self.assertEqual(result.missing_league_ids, [])
        self.assertEqual(result.failed_league_ids, [])
        self.assertEqual(result.failed_odds_sports, [])
        self.assertEqual(result.skipped_odds_sports, [])

        self.assertIsNone(result.error_message)

    def test_explicit_pipeline_result_initialization(self):
        """PMT-010: Verify explicitly provided pipeline values."""
        result = PipelineResult(
            status=ExecutionStatus.FAILED,
            started_at=self.started_at,
            finished_at=self.finished_at,
            sportsdb_matches=10,
            odds_events=20,
            matched_events=8,
            missing_league_ids=["4329"],
            failed_league_ids=["4330"],
            failed_odds_sports=["soccer_germany_bundesliga"],
            skipped_odds_sports=["soccer_italy_serie_a"],
            error_message="Pipeline execution failed.",
        )

        self.assertEqual(result.status, ExecutionStatus.FAILED)
        self.assertEqual(result.started_at, self.started_at)
        self.assertEqual(result.finished_at, self.finished_at)

        self.assertEqual(result.sportsdb_matches, 10)
        self.assertEqual(result.odds_events, 20)
        self.assertEqual(result.matched_events, 8)

        self.assertEqual(result.missing_league_ids, ["4329"])
        self.assertEqual(result.failed_league_ids, ["4330"])
        self.assertEqual(
            result.failed_odds_sports,
            ["soccer_germany_bundesliga"],
        )
        self.assertEqual(
            result.skipped_odds_sports,
            ["soccer_italy_serie_a"],
        )

        self.assertEqual(
            result.error_message,
            "Pipeline execution failed.",
        )

    def test_independent_pipeline_diagnostic_lists(self):
        """PMT-011: Verify independent mutable diagnostic defaults."""
        first = PipelineResult(**self.arguments)
        second = PipelineResult(**self.arguments)

        fields = (
            "missing_league_ids",
            "failed_league_ids",
            "failed_odds_sports",
            "skipped_odds_sports",
        )

        for field_name in fields:
            with self.subTest(field=field_name):
                first_list = getattr(first, field_name)
                second_list = getattr(second, field_name)

                self.assertIsNot(first_list, second_list)

                first_list.append("test")

                self.assertEqual(first_list, ["test"])
                self.assertEqual(second_list, [])

    def test_required_pipeline_arguments(self):
        """PMT-012: Verify that all required arguments are mandatory."""
        for field_name in self.arguments:
            with self.subTest(missing_argument=field_name):
                incomplete_arguments = self.arguments.copy()
                del incomplete_arguments[field_name]

                with self.assertRaises(TypeError):
                    PipelineResult(**incomplete_arguments)

    def test_positive_execution_duration(self):
        """PMT-013: Verify positive execution duration."""
        result = PipelineResult(**self.arguments)

        self.assertEqual(result.duration_seconds, 30.0)
        self.assertIsInstance(result.duration_seconds, float)

    def test_zero_execution_duration(self):
        """PMT-014: Verify zero execution duration."""
        result = PipelineResult(
            status=ExecutionStatus.SUCCESS,
            started_at=self.started_at,
            finished_at=self.started_at,
        )

        self.assertEqual(result.duration_seconds, 0.0)

    def test_fractional_execution_duration(self):
        """PMT-015: Verify fractional execution duration."""
        result = PipelineResult(
            status=ExecutionStatus.SUCCESS,
            started_at=self.started_at,
            finished_at=self.started_at + timedelta(seconds=2.5),
        )

        self.assertEqual(result.duration_seconds, 2.5)
