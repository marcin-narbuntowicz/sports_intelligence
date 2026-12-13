"""Persist processed datasets and diagnostic results."""

from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from config.settings import StorageConfig
from processing.data_cleaning import CleaningResult
from processing.data_quality import ValidationResult
from processing.event_matcher import EventMatchingResult
from storage.json_storage import save_json


def _resolve_storage_directory(
    directory: str | Path | None
) -> Path:
    """Resolve the root directory for processing results."""

    if directory is None:
        return StorageConfig.DEFAULT_DIRECTORY

    return Path(directory).resolve()


def _prepare_unvalidated_data(
    dataframe: pd.DataFrame
) -> pd.DataFrame:
    """Prepare intermediate and diagnostic data for JSON storage.

    Positive and negative infinity in floating-point columns
    are represented as strings to preserve invalid values.

    The original DataFrame is not modified.
    """

    if not dataframe.columns.is_unique:
        raise ValueError(
            "DataFrame contains duplicate column names."
        )

    prepared_data = dataframe.copy(deep=True)

    for column in prepared_data.select_dtypes(
        include=["floating"]
    ).columns:

        values = prepared_data[column]

        positive_mask = values.eq(np.inf).fillna(False)
        negative_mask = values.eq(-np.inf).fillna(False)

        if positive_mask.any() or negative_mask.any():

            converted_values = values.astype(object)

            converted_values.loc[positive_mask] = "Infinity"
            converted_values.loc[negative_mask] = "-Infinity"

            prepared_data[column] = converted_values

    return prepared_data


def save_normalized_data(
    matches: pd.DataFrame,
    odds: pd.DataFrame,
    *,
    directory: str | Path | None = None
) -> None:
    """Save normalized match and odds datasets."""

    storage_directory = _resolve_storage_directory(
        directory
    )

    normalized_directory = (
        storage_directory / "normalized"
    )

    save_json(
        _prepare_unvalidated_data(matches),
        "matches.json",
        directory=normalized_directory
    )

    save_json(
        _prepare_unvalidated_data(odds),
        "odds.json",
        directory=normalized_directory
    )


def save_cleaning_results(
    matches_result: CleaningResult,
    odds_result: CleaningResult,
    *,
    directory: str | Path | None = None
) -> None:
    """Save accepted and rejected data cleaning results."""

    storage_directory = _resolve_storage_directory(
        directory
    )

    cleaned_directory = storage_directory / "cleaned"
    diagnostics_directory = storage_directory / "diagnostics"

    save_json(
        _prepare_unvalidated_data(matches_result.accepted),
        "matches.json",
        directory=cleaned_directory
    )

    save_json(
        _prepare_unvalidated_data(odds_result.accepted),
        "odds.json",
        directory=cleaned_directory
    )

    save_json(
        _prepare_unvalidated_data(matches_result.rejected),
        "cleaning_rejected_matches.json",
        directory=diagnostics_directory
    )

    save_json(
        _prepare_unvalidated_data(odds_result.rejected),
        "cleaning_rejected_odds.json",
        directory=diagnostics_directory
    )


def save_validation_results(
    matches_result: ValidationResult,
    odds_result: ValidationResult,
    *,
    directory: str | Path | None = None
) -> None:
    """Save accepted and rejected data validation results."""

    storage_directory = _resolve_storage_directory(
        directory
    )

    validated_directory = storage_directory / "validated"
    diagnostics_directory = storage_directory / "diagnostics"

    save_json(
        matches_result.accepted,
        "matches.json",
        directory=validated_directory
    )

    save_json(
        odds_result.accepted,
        "odds.json",
        directory=validated_directory
    )

    save_json(
        _prepare_unvalidated_data(matches_result.rejected),
        "validation_rejected_matches.json",
        directory=diagnostics_directory
    )

    save_json(
        _prepare_unvalidated_data(odds_result.rejected),
        "validation_rejected_odds.json",
        directory=diagnostics_directory
    )


def save_event_matching_results(
    result: EventMatchingResult,
    *,
    directory: str | Path | None = None
) -> None:
    """Save event mappings and event matching diagnostics."""

    storage_directory = _resolve_storage_directory(
        directory
    )

    matched_directory = storage_directory / "matched"
    diagnostics_directory = storage_directory / "diagnostics"

    save_json(
        result.matched,
        "event_mapping.json",
        directory=matched_directory
    )

    diagnostic_datasets = {
        "unmatched_matches.json": result.unmatched_matches,
        "unmatched_odds.json": result.unmatched_odds,
        "ambiguous_matches.json": result.ambiguous_matches,
        "ambiguous_odds.json": result.ambiguous_odds,
        "inconsistent_matches.json": result.inconsistent_matches,
        "inconsistent_odds.json": result.inconsistent_odds
    }

    for filename, dataframe in diagnostic_datasets.items():

        save_json(
            _prepare_unvalidated_data(dataframe),
            filename,
            directory=diagnostics_directory
        )


def save_processing_stats(
    matches_cleaning_result: CleaningResult,
    odds_cleaning_result: CleaningResult,
    matches_validation_result: ValidationResult,
    odds_validation_result: ValidationResult,
    event_matching_result: EventMatchingResult,
    *,
    directory: str | Path | None = None,
    generated_at: datetime | None = None
) -> None:
    """Save aggregated processing statistics and metadata.

    An optional timestamp allows deterministic metadata
    generation. Otherwise, the current UTC time is used.
    """

    storage_directory = _resolve_storage_directory(
        directory
    )

    metadata_directory = storage_directory / "metadata"

    if generated_at is None:
        generated_at = datetime.now(timezone.utc)

    processing_stats = {
        "generated_at": generated_at,
        "cleaning": {
            "matches": asdict(
                matches_cleaning_result.stats
            ),
            "odds": asdict(
                odds_cleaning_result.stats
            )
        },
        "validation": {
            "matches": asdict(
                matches_validation_result.stats
            ),
            "odds": asdict(
                odds_validation_result.stats
            )
        },
        "event_matching": asdict(
            event_matching_result.stats
        )
    }

    save_json(
        processing_stats,
        "processing_stats.json",
        directory=metadata_directory
    )
