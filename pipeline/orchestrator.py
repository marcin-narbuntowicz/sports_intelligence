"""Coordinate sports data collection, processing, and storage."""

import time
from datetime import datetime, timezone

from collectors.exceptions import CollectorError, QuotaExhaustedError
from collectors.odds_collector import OddsCollector
from collectors.sportsdb_collector import SportsDBCollector
from config.league_mapping import (
    SPORTSDB_TO_ODDS_LEAGUE_MAPPING,
    get_odds_sport_key,
)
from config.settings import HttpConfig, StorageConfig
from pipeline.models import (
    CollectionResult,
    ExecutionStatus,
    PipelineResult,
    ProcessingResult,
)
from processing.data_cleaning import clean_matches, clean_odds
from processing.data_quality import validate_matches, validate_odds
from processing.event_matcher import match_events
from processing.odds_normalizer import normalize_odds
from processing.sportsdb_normalizer import normalize_matches
from storage.json_storage import save_json
from storage.processing_storage import (
    save_cleaning_results,
    save_event_matching_results,
    save_normalized_data,
    save_processing_stats,
    save_validation_results,
)


def _select_leagues(
    league_catalog: list[dict],
) -> tuple[list[dict], list[str]]:
    """Select unique configured leagues and identify missing league IDs."""
    selected_leagues: list[dict] = []
    seen_league_ids: set[str] = set()

    for league in league_catalog:
        league_id = league["idLeague"]

        if get_odds_sport_key(league_id) is None:
            continue

        if league_id in seen_league_ids:
            continue

        selected_leagues.append(league)
        seen_league_ids.add(league_id)

    missing_league_ids = [
        league_id
        for league_id in SPORTSDB_TO_ODDS_LEAGUE_MAPPING
        if league_id not in seen_league_ids
    ]

    return selected_leagues, missing_league_ids


def _collect_matches(
    collector: SportsDBCollector,
    result: CollectionResult,
) -> None:
    """Collect SportsDB matches and record collection diagnostics."""
    for index, league in enumerate(result.leagues):
        league_id = league["idLeague"]

        try:
            matches = collector.get_matches(league_id)
            result.matches.extend(matches)
            result.successful_league_ids.append(league_id)

        except CollectorError:
            result.failed_league_ids.append(league_id)

        if index < len(result.leagues) - 1:
            time.sleep(HttpConfig.REQUEST_DELAY)


def _collect_odds(
    collector: OddsCollector,
    result: CollectionResult,
) -> None:
    """Collect odds and stop further requests when quota is exhausted."""
    sport_keys: list[str] = []
    seen_sport_keys: set[str] = set()

    for league in result.leagues:
        sport_key = get_odds_sport_key(league["idLeague"])

        if sport_key is None or sport_key in seen_sport_keys:
            continue

        sport_keys.append(sport_key)
        seen_sport_keys.add(sport_key)

    for index, sport_key in enumerate(sport_keys):
        try:
            odds = collector.get_odds(sport_key)
            result.odds.extend(odds)
            result.successful_odds_sports.append(sport_key)

        except QuotaExhaustedError:
            result.failed_odds_sports.append(sport_key)
            result.skipped_odds_sports.extend(sport_keys[index + 1:])
            break

        except CollectorError:
            result.failed_odds_sports.append(sport_key)

        if index < len(sport_keys) - 1:
            time.sleep(HttpConfig.REQUEST_DELAY)


def _collect_data(
    sportsdb_collector: SportsDBCollector,
    odds_collector: OddsCollector,
    result: CollectionResult,
) -> None:
    """Coordinate collection from both configured data providers."""
    league_catalog = sportsdb_collector.get_leagues()

    selected_leagues, missing_league_ids = _select_leagues(
        league_catalog
    )

    result.leagues = selected_leagues
    result.missing_league_ids = missing_league_ids

    if not result.leagues:
        return

    time.sleep(HttpConfig.REQUEST_DELAY)

    _collect_matches(sportsdb_collector, result)
    _collect_odds(odds_collector, result)


def _assess_collection(
    collection: CollectionResult,
) -> ExecutionStatus:
    """Determine collection status from data availability and diagnostics."""
    if not collection.matches or not collection.odds:
        return ExecutionStatus.FAILED

    if (
        collection.missing_league_ids
        or collection.failed_league_ids
        or collection.failed_odds_sports
        or collection.skipped_odds_sports
    ):
        return ExecutionStatus.PARTIAL

    return ExecutionStatus.SUCCESS


def _process_data(
    collection: CollectionResult,
) -> ProcessingResult:
    """Normalize, clean, validate, and match collected sports data."""
    normalized_matches = normalize_matches(collection.matches)
    normalized_odds = normalize_odds(collection.odds)

    matches_cleaning = clean_matches(normalized_matches)
    odds_cleaning = clean_odds(normalized_odds)

    matches_validation = validate_matches(matches_cleaning.accepted)
    odds_validation = validate_odds(odds_cleaning.accepted)

    if (
        matches_validation.accepted.empty
        or odds_validation.accepted.empty
    ):
        raise ValueError("Validated data is missing from a required source.")

    event_matching = match_events(
        matches_validation.accepted,
        odds_validation.accepted,
    )

    return ProcessingResult(
        normalized_matches=normalized_matches,
        normalized_odds=normalized_odds,
        matches_cleaning=matches_cleaning,
        odds_cleaning=odds_cleaning,
        matches_validation=matches_validation,
        odds_validation=odds_validation,
        event_matching=event_matching,
    )


def _save_complete_data(
    collection: CollectionResult,
    processing: ProcessingResult,
) -> None:
    """Save complete raw and processed sports data."""
    save_json(collection.leagues, "leagues.json")
    save_json(collection.matches, "matches.json")
    save_json(collection.odds, "odds.json")

    save_normalized_data(
        processing.normalized_matches,
        processing.normalized_odds,
    )

    save_cleaning_results(
        processing.matches_cleaning,
        processing.odds_cleaning,
    )

    save_validation_results(
        processing.matches_validation,
        processing.odds_validation,
    )

    save_event_matching_results(processing.event_matching)

    save_processing_stats(
        processing.matches_cleaning,
        processing.odds_cleaning,
        processing.matches_validation,
        processing.odds_validation,
        processing.event_matching,
    )


def _save_partial_data(
    collection: CollectionResult,
) -> None:
    """Save partial collection data without overwriting complete results."""
    partial_directory = StorageConfig.DEFAULT_DIRECTORY / "partial"

    save_json(collection.leagues, "leagues.json", directory=partial_directory)
    save_json(collection.matches, "matches.json", directory=partial_directory)
    save_json(collection.odds, "odds.json", directory=partial_directory)

    collection_stats = {
        "status": ExecutionStatus.PARTIAL.name,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "sportsdb_matches": len(collection.matches),
        "odds_events": len(collection.odds),
        "missing_league_ids": collection.missing_league_ids,
        "failed_league_ids": collection.failed_league_ids,
        "failed_odds_sports": collection.failed_odds_sports,
        "skipped_odds_sports": collection.skipped_odds_sports,
        "successful_league_ids": collection.successful_league_ids,
        "successful_odds_sports": collection.successful_odds_sports,
    }

    save_json(
        collection_stats,
        "collection_stats.json",
        directory=partial_directory,
    )


def _build_result(
    status: ExecutionStatus,
    started_at: datetime,
    collection: CollectionResult,
    processing: ProcessingResult | None = None,
    error_message: str | None = None,
) -> PipelineResult:
    """Construct the final pipeline execution result."""
    matched_events = (
        processing.event_matching.stats.matched_events
        if processing is not None
        else 0
    )

    return PipelineResult(
        status=status,
        started_at=started_at,
        finished_at=datetime.now(timezone.utc),
        sportsdb_matches=len(collection.matches),
        odds_events=len(collection.odds),
        matched_events=matched_events,
        missing_league_ids=collection.missing_league_ids,
        failed_league_ids=collection.failed_league_ids,
        failed_odds_sports=collection.failed_odds_sports,
        skipped_odds_sports=collection.skipped_odds_sports,
        error_message=error_message,
    )


def run_pipeline() -> PipelineResult:
    """Execute the sports data pipeline and return its final result."""
    started_at = datetime.now(timezone.utc)
    collection = CollectionResult()
    processing: ProcessingResult | None = None
    stage = "collector initialization"

    try:
        sportsdb_collector = SportsDBCollector()
        odds_collector = OddsCollector()

        stage = "data collection"

        _collect_data(
            sportsdb_collector,
            odds_collector,
            collection,
        )

        stage = "collection assessment"
        status = _assess_collection(collection)

        if status == ExecutionStatus.FAILED:
            return _build_result(
                status=ExecutionStatus.FAILED,
                started_at=started_at,
                collection=collection,
                error_message=(
                    "Required data is missing from one or both sources."
                ),
            )

        if status == ExecutionStatus.PARTIAL:
            stage = "partial data storage"
            _save_partial_data(collection)

            return _build_result(
                status=ExecutionStatus.PARTIAL,
                started_at=started_at,
                collection=collection,
            )

        stage = "data processing"
        processing = _process_data(collection)

        stage = "complete data storage"
        _save_complete_data(collection, processing)

        return _build_result(
            status=ExecutionStatus.SUCCESS,
            started_at=started_at,
            collection=collection,
            processing=processing,
        )

    except CollectorError as error:
        return _build_result(
            status=ExecutionStatus.FAILED,
            started_at=started_at,
            collection=collection,
            processing=processing,
            error_message=str(error),
        )

    except Exception as error:
        return _build_result(
            status=ExecutionStatus.FAILED,
            started_at=started_at,
            collection=collection,
            processing=processing,
            error_message=(
                f"Pipeline execution failed during {stage}: "
                f"{type(error).__name__}."
            ),
        )
