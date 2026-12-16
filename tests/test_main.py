"""Unit tests for the sports intelligence application entry point."""

import runpy
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone
from io import StringIO
from unittest.mock import patch

from main import main, print_summary
from pipeline.models import ExecutionStatus, PipelineResult


class TestMainExecution(unittest.TestCase):
    """Verify application execution and exit code handling."""

    def setUp(self):
        self.started_at = datetime(
            2026, 12, 16, 16, 0, 0,
            tzinfo=timezone.utc,
        )

        self.finished_at = datetime(
            2026, 12, 16, 16, 0, 15,
            tzinfo=timezone.utc,
        )

        pipeline_patcher = patch("main.run_pipeline")
        self.mock_pipeline = pipeline_patcher.start()
        self.addCleanup(pipeline_patcher.stop)

        summary_patcher = patch("main.print_summary")
        self.mock_summary = summary_patcher.start()
        self.addCleanup(summary_patcher.stop)

        self.result = PipelineResult(
            status=ExecutionStatus.SUCCESS,
            started_at=self.started_at,
            finished_at=self.finished_at,
            sportsdb_matches=10,
            odds_events=10,
            matched_events=8,
        )

        self.mock_pipeline.return_value = self.result

    def test_successful_execution(self):
        """MIT-001: Return exit code 0 for successful execution."""
        self.result.status = ExecutionStatus.SUCCESS

        exit_code = main()

        self.assertEqual(exit_code, 0)
        self.assertIs(type(exit_code), int)

    def test_failed_execution(self):
        """MIT-002: Return exit code 1 for failed execution."""
        self.result.status = ExecutionStatus.FAILED

        exit_code = main()

        self.assertEqual(exit_code, 1)
        self.assertIs(type(exit_code), int)

    def test_partial_execution(self):
        """MIT-003: Return exit code 2 for partial execution."""
        self.result.status = ExecutionStatus.PARTIAL

        exit_code = main()

        self.assertEqual(exit_code, 2)
        self.assertIs(type(exit_code), int)
    def test_pipeline_called_once(self):
        """MIT-004: Execute the pipeline exactly once."""
        main()

        self.mock_pipeline.assert_called_once_with()

    def test_result_passed_to_summary(self):
        """MIT-005: Pass the pipeline result to summary reporting."""
        main()

        self.mock_summary.assert_called_once_with(self.result)

        reported_result = self.mock_summary.call_args.args[0]

        self.assertIs(reported_result, self.result)


class TestSummaryReporting(unittest.TestCase):
    """Verify pipeline execution summary output."""

    def setUp(self):
        self.result = PipelineResult(
            status=ExecutionStatus.SUCCESS,
            started_at=datetime(
                2026, 12, 16, 16, 0, 0,
                tzinfo=timezone.utc,
            ),
            finished_at=datetime(
                2026, 12, 16, 16, 0, 15, 250000,
                tzinfo=timezone.utc,
            ),
            sportsdb_matches=10,
            odds_events=12,
            matched_events=8,
        )

    def _capture_summary(self) -> str:
        """Capture summary output as a string."""
        output = StringIO()

        with redirect_stdout(output):
            print_summary(self.result)

        return output.getvalue()

    def test_execution_metrics_are_displayed(self):
        """MIT-006: Display execution status and metrics."""
        expected_statuses = [
            (ExecutionStatus.SUCCESS, "SUCCESS"),
            (ExecutionStatus.FAILED, "FAILED"),
            (ExecutionStatus.PARTIAL, "PARTIAL"),
        ]

        for status, expected_name in expected_statuses:
            with self.subTest(status=status):
                self.result.status = status

                output = self._capture_summary()

                self.assertIn(
                    "PIPELINE EXECUTION SUMMARY",
                    output,
                )
                self.assertIn(
                    f"Status: {expected_name}",
                    output,
                )
                self.assertIn("SportsDB matches: 10", output)
                self.assertIn("Odds events: 12", output)
                self.assertIn("Matched events: 8", output)
                self.assertIn("Duration: 15.25 seconds", output)

    def test_missing_league_ids_are_displayed(self):
        """MIT-007: Display missing league identifiers."""
        self.result.status = ExecutionStatus.PARTIAL
        self.result.missing_league_ids = ["4328", "4331"]

        output = self._capture_summary()

        self.assertIn(
            "Missing league IDs: 4328, 4331",
            output,
        )

    def test_failed_league_ids_are_displayed(self):
        """MIT-008: Display failed league identifiers."""
        self.result.status = ExecutionStatus.PARTIAL
        self.result.failed_league_ids = ["4335", "4336"]

        output = self._capture_summary()

        self.assertIn(
            "Failed league IDs: 4335, 4336",
            output,
        )

    def test_failed_odds_sports_are_displayed(self):
        """MIT-009: Display failed odds sport keys."""
        self.result.status = ExecutionStatus.PARTIAL
        self.result.failed_odds_sports = [
            "soccer_epl",
            "soccer_spain_la_liga",
        ]

        output = self._capture_summary()

        self.assertIn(
            "Failed odds sports: soccer_epl, "
            "soccer_spain_la_liga",
            output,
        )

    def test_skipped_odds_sports_are_displayed(self):
        """MIT-010: Display skipped odds sport keys."""
        self.result.status = ExecutionStatus.PARTIAL
        self.result.skipped_odds_sports = [
            "soccer_italy_serie_a",
            "soccer_france_ligue_one",
        ]

        output = self._capture_summary()

        self.assertIn(
            "Skipped odds sports: soccer_italy_serie_a, "
            "soccer_france_ligue_one",
            output,
        )

    def test_error_message_is_displayed(self):
        """MIT-011: Display pipeline execution errors."""
        self.result.status = ExecutionStatus.FAILED
        self.result.error_message = (
            "Required data is missing from one or both sources."
        )

        output = self._capture_summary()

        self.assertIn(
            "Error: Required data is missing "
            "from one or both sources.",
            output,
        )

    def test_empty_diagnostics_are_not_displayed(self):
        """MIT-012: Omit empty diagnostic information."""
        output = self._capture_summary()

        diagnostic_labels = [
            "Missing league IDs:",
            "Failed league IDs:",
            "Failed odds sports:",
            "Skipped odds sports:",
            "Error:",
        ]

        for label in diagnostic_labels:
            with self.subTest(label=label):
                self.assertNotIn(label, output)


class TestApplicationEntryPoint(unittest.TestCase):
    """Verify application entry point and process exit codes."""

    def test_application_exit_code(self):
        """MIT-013: Propagate pipeline status as process exit code."""
        now = datetime(
            2026, 12, 16, 16, 0, 0,
            tzinfo=timezone.utc,
        )

        expected_statuses = [
            (ExecutionStatus.SUCCESS, 0),
            (ExecutionStatus.FAILED, 1),
            (ExecutionStatus.PARTIAL, 2),
        ]

        for status, expected_code in expected_statuses:
            with self.subTest(status=status):
                result = PipelineResult(
                    status=status,
                    started_at=now,
                    finished_at=now,
                )

                with patch(
                    "pipeline.orchestrator.run_pipeline",
                    return_value=result,
                ) as mock_pipeline:
                    with redirect_stdout(StringIO()):
                        with self.assertRaises(SystemExit) as context:
                            runpy.run_module(
                                "main",
                                run_name="__main__",
                            )

                    self.assertEqual(
                        context.exception.code,
                        expected_code,
                    )

                    mock_pipeline.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
