"""Data models for pipeline execution."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import IntEnum

import pandas as pd

from processing.data_cleaning import CleaningResult
from processing.data_quality import ValidationResult
from processing.event_matcher import EventMatchingResult


class ExecutionStatus(IntEnum):
    """Represent pipeline execution status and exit codes."""

    SUCCESS = 0
    FAILED = 1
    PARTIAL = 2


@dataclass
class CollectionResult:
    """Store raw collected data and collection diagnostics."""

    leagues: list[dict] = field(default_factory=list)
    matches: list[dict] = field(default_factory=list)
    odds: list[dict] = field(default_factory=list)

    missing_league_ids: list[str] = field(default_factory=list)
    failed_league_ids: list[str] = field(default_factory=list)
    failed_odds_sports: list[str] = field(default_factory=list)
    skipped_odds_sports: list[str] = field(default_factory=list)

    successful_league_ids: list[str] = field(default_factory=list)
    successful_odds_sports: list[str] = field(default_factory=list)


@dataclass
class ProcessingResult:
    """Store results of all data processing stages."""

    normalized_matches: pd.DataFrame
    normalized_odds: pd.DataFrame

    matches_cleaning: CleaningResult
    odds_cleaning: CleaningResult

    matches_validation: ValidationResult
    odds_validation: ValidationResult

    event_matching: EventMatchingResult


@dataclass
class PipelineResult:
    """Represent the final outcome of pipeline execution."""

    status: ExecutionStatus
    started_at: datetime
    finished_at: datetime

    sportsdb_matches: int = 0
    odds_events: int = 0
    matched_events: int = 0

    missing_league_ids: list[str] = field(default_factory=list)
    failed_league_ids: list[str] = field(default_factory=list)
    failed_odds_sports: list[str] = field(default_factory=list)
    skipped_odds_sports: list[str] = field(default_factory=list)

    error_message: str | None = None

    @property
    def duration_seconds(self) -> float:
        """Return the pipeline execution duration in seconds."""
        return (self.finished_at - self.started_at).total_seconds()
