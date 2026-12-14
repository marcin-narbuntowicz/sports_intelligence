"""Data models for pipeline execution."""

from dataclasses import dataclass, field
from enum import IntEnum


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
