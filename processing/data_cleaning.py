
from dataclasses import dataclass

import pandas as pd

from processing.odds_normalizer import ODDS_COLUMNS
from processing.sportsdb_normalizer import (
    SPORTSDB_COLUMN_MAPPING
)


SPORTSDB_CRITICAL_COLUMNS = [
    "event_id",
    "league_id",
    "sport",
    "home_team",
    "away_team",
    "commence_time"
]

SPORTSDB_BUSINESS_KEY = [
    "event_id"
]

ODDS_CRITICAL_COLUMNS = [
    "event_id",
    "sport_key",
    "commence_time",
    "home_team",
    "away_team",
    "bookmaker_key",
    "market_key",
    "market_last_update",
    "outcome_name",
    "price"
]

ODDS_BUSINESS_KEY = [
    "event_id",
    "bookmaker_key",
    "market_key",
    "outcome_name"
]

ODDS_TEMPORAL_KEY = [
    *ODDS_BUSINESS_KEY,
    "market_last_update"
]


@dataclass
class CleaningStats:
    """Statistics describing data cleaning operations."""

    input_rows: int
    accepted_rows: int
    rejected_rows: int
    missing_value_rows: int
    exact_duplicates_removed: int
    conflicting_rows: int


@dataclass
class CleaningResult:
    """Result of a data cleaning operation."""

    accepted: pd.DataFrame
    rejected: pd.DataFrame
    stats: CleaningStats



def _validate_input(
    dataframe: pd.DataFrame,
    expected_columns: list[str]
) -> None:
    """Validate the normalized DataFrame structure."""

    if not isinstance(dataframe, pd.DataFrame):
        raise TypeError("Input must be a pandas DataFrame.")

    if not dataframe.columns.is_unique:
        raise ValueError("Duplicate column names detected.")

    missing_columns = [
        column
        for column in expected_columns
        if column not in dataframe.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Missing required columns: {missing_columns}"
        )

    unexpected_columns = [
        column
        for column in dataframe.columns
        if column not in expected_columns
    ]

    if unexpected_columns:
        raise ValueError(
            f"Unexpected columns: {unexpected_columns}"
        )


def _find_missing_values(
    dataframe: pd.DataFrame,
    critical_columns: list[str]
) -> pd.DataFrame:
    """Identify missing values in critical columns.

    Null values and empty or whitespace-only strings
    are treated as missing values.

    Returns:
        Boolean DataFrame indicating missing values.
    """

    missing_values = dataframe[critical_columns].isna()

    for column in critical_columns:
        if pd.api.types.is_string_dtype(dataframe[column]):
            blank_values = (
                dataframe[column]
                .str.strip()
                .eq("")
                .fillna(False)
            )

            missing_values[column] = (
                missing_values[column] | blank_values
            )

    return missing_values


def _clean_dataframe(
    dataframe: pd.DataFrame,
    expected_columns: list[str],
    critical_columns: list[str],
    identity_key: list[str]
) -> CleaningResult:
    """Clean normalized data using a provider-specific policy."""

    _validate_input(dataframe, expected_columns)

    working_df = (
        dataframe[expected_columns]
        .copy()
        .reset_index(drop=True)
    )

    input_rows = len(working_df)

    # Detect missing critical values
    missing_values = _find_missing_values(
        working_df,
        critical_columns
    )

    missing_mask = missing_values.any(axis=1)

    missing_rows = working_df.loc[missing_mask].copy()

    missing_rows["rejection_reason"] = (
        "missing_critical_values"
    )

    valid_rows = working_df.loc[~missing_mask].copy()

    # Remove exact duplicates
    duplicate_mask = valid_rows.duplicated(keep="first")

    exact_duplicates_removed = int(duplicate_mask.sum())

    unique_rows = valid_rows.loc[~duplicate_mask].copy()

    # Detect conflicting identity keys
    conflict_mask = unique_rows.duplicated(
        subset=identity_key,
        keep=False
    )

    conflicting_rows = unique_rows.loc[
        conflict_mask
    ].copy()

    conflicting_rows["rejection_reason"] = (
        "conflicting_identity_key"
    )

    # Prepare accepted and rejected records
    accepted = unique_rows.loc[
        ~conflict_mask
    ].reset_index(drop=True)

    rejected = pd.concat(
        [missing_rows, conflicting_rows],
        ignore_index=True
    )

    rejected["rejection_reason"] = (
        rejected["rejection_reason"].astype("string")
    )

    # Calculate cleaning statistics
    stats = CleaningStats(
        input_rows=input_rows,
        accepted_rows=len(accepted),
        rejected_rows=len(rejected),
        missing_value_rows=len(missing_rows),
        exact_duplicates_removed=exact_duplicates_removed,
        conflicting_rows=len(conflicting_rows)
    )

    # Verify data reconciliation
    if stats.input_rows != (
        stats.accepted_rows
        + stats.rejected_rows
        + stats.exact_duplicates_removed
    ):
        raise RuntimeError(
            "Data cleaning reconciliation failed."
        )

    if stats.rejected_rows != (
        stats.missing_value_rows
        + stats.conflicting_rows
    ):
        raise RuntimeError(
            "Rejected records reconciliation failed."
        )

    return CleaningResult(
        accepted=accepted,
        rejected=rejected,
        stats=stats
    )


def clean_matches(
    matches: pd.DataFrame
) -> CleaningResult:
    """Clean normalized SportsDB match records."""

    return _clean_dataframe(
        dataframe=matches,
        expected_columns=list(
            SPORTSDB_COLUMN_MAPPING.values()
        ),
        critical_columns=SPORTSDB_CRITICAL_COLUMNS,
        identity_key=SPORTSDB_BUSINESS_KEY
    )


def clean_odds(
    odds: pd.DataFrame
) -> CleaningResult:
    """Clean normalized Odds API records."""

    return _clean_dataframe(
        dataframe=odds,
        expected_columns=ODDS_COLUMNS,
        critical_columns=ODDS_CRITICAL_COLUMNS,
        identity_key=ODDS_TEMPORAL_KEY
    )
