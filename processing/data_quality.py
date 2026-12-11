
from dataclasses import dataclass

import numpy as np
import pandas as pd

from processing.odds_normalizer import (
    ODDS_COLUMNS,
    ODDS_DTYPES
)
from processing.sportsdb_normalizer import (
    SPORTSDB_COLUMN_MAPPING,
    SPORTSDB_DTYPES
)


SUPPORTED_MARKETS = {"h2h"}

DRAW_OUTCOME = "Draw"

ODDS_MARKET_GROUP_KEY = [
    "event_id",
    "bookmaker_key",
    "market_key",
    "market_last_update"
]


@dataclass
class ValidationStats:
    """Statistics describing data quality validation."""

    input_rows: int
    accepted_rows: int
    rejected_rows: int
    record_failure_rows: int
    market_failure_rows: int


@dataclass
class ValidationResult:
    """Result of a data quality validation operation."""

    accepted: pd.DataFrame
    rejected: pd.DataFrame
    stats: ValidationStats


def _validate_input(
    dataframe: pd.DataFrame,
    expected_columns: list[str],
    expected_dtypes: dict[str, str]
) -> None:
    """Validate the structure and types of cleaned data."""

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

    for column, expected_dtype in expected_dtypes.items():
        if str(dataframe[column].dtype) != expected_dtype:
            raise TypeError(
                f"Invalid dtype for {column}: "
                f"expected {expected_dtype}, "
                f"received {dataframe[column].dtype}"
            )


def _add_validation_reason(
    reasons: pd.Series,
    mask: pd.Series,
    reason: str
) -> None:
    """Append a validation reason to matching records."""

    mask = mask.fillna(False)

    existing_reasons = reasons.loc[mask]

    reasons.loc[mask] = (
        existing_reasons.where(
            existing_reasons.eq(""),
            existing_reasons + ";"
        )
        + reason
    )


def _build_validation_result(
    dataframe: pd.DataFrame,
    reasons: pd.Series,
    record_failure_mask: pd.Series,
    market_failure_mask: pd.Series
) -> ValidationResult:
    """Build validation results and reconcile record counts."""

    rejected_mask = reasons.ne("")

    accepted = dataframe.loc[
        ~rejected_mask
    ].copy().reset_index(drop=True)

    rejected = dataframe.loc[
        rejected_mask
    ].copy()

    rejected["validation_reason"] = reasons.loc[
        rejected_mask
    ]

    rejected = rejected.reset_index(drop=True)

    stats = ValidationStats(
        input_rows=len(dataframe),
        accepted_rows=len(accepted),
        rejected_rows=len(rejected),
        record_failure_rows=int(
            record_failure_mask.sum()
        ),
        market_failure_rows=int(
            market_failure_mask.sum()
        )
    )

    if stats.input_rows != (
        stats.accepted_rows + stats.rejected_rows
    ):
        raise RuntimeError(
            "Data quality reconciliation failed."
        )

    return ValidationResult(
        accepted=accepted,
        rejected=rejected,
        stats=stats
    )


def validate_matches(
    matches: pd.DataFrame
) -> ValidationResult:
    """Validate cleaned SportsDB match records."""

    expected_columns = list(
        SPORTSDB_COLUMN_MAPPING.values()
    )

    _validate_input(
        matches,
        expected_columns,
        SPORTSDB_DTYPES
    )

    dataframe = (
        matches[expected_columns]
        .copy()
        .reset_index(drop=True)
    )

    reasons = pd.Series(
        "",
        index=dataframe.index,
        dtype="string"
    )

    # Validate team names
    identical_teams = (
        dataframe["home_team"].str.strip().str.casefold()
        == dataframe["away_team"].str.strip().str.casefold()
    )

    _add_validation_reason(
        reasons,
        identical_teams,
        "identical_teams"
    )

    # Validate team identifiers
    identical_team_ids = (
        dataframe["home_team_id"].notna()
        & dataframe["away_team_id"].notna()
        & dataframe["home_team_id"].str.strip().ne("")
        & dataframe["away_team_id"].str.strip().ne("")
        & dataframe["home_team_id"].str.strip().eq(
            dataframe["away_team_id"].str.strip()
        )
    )

    _add_validation_reason(
        reasons,
        identical_team_ids,
        "identical_team_ids"
    )

    # Validate home score
    _add_validation_reason(
        reasons,
        dataframe["home_score"].lt(0),
        "negative_home_score"
    )

    # Validate away score
    _add_validation_reason(
        reasons,
        dataframe["away_score"].lt(0),
        "negative_away_score"
    )

    # Validate round number
    _add_validation_reason(
        reasons,
        dataframe["round"].le(0),
        "invalid_round"
    )

    record_failure_mask = reasons.ne("")

    market_failure_mask = pd.Series(
        False,
        index=dataframe.index,
        dtype=bool
    )

    return _build_validation_result(
        dataframe=dataframe,
        reasons=reasons,
        record_failure_mask=record_failure_mask,
        market_failure_mask=market_failure_mask
    )


def _validate_odds_records(
    dataframe: pd.DataFrame,
    reasons: pd.Series
) -> pd.Series:
    """Validate individual odds records."""

    # Validate finite prices
    finite_prices = np.isfinite(dataframe["price"])

    _add_validation_reason(
        reasons,
        ~finite_prices,
        "non_finite_price"
    )

    # Validate decimal odds
    _add_validation_reason(
        reasons,
        finite_prices & dataframe["price"].le(1.0),
        "invalid_price"
    )

    # Normalize team and outcome names for comparison
    home_teams = (
        dataframe["home_team"].str.strip().str.casefold()
    )

    away_teams = (
        dataframe["away_team"].str.strip().str.casefold()
    )

    outcomes = (
        dataframe["outcome_name"].str.strip().str.casefold()
    )

    # Validate team names
    _add_validation_reason(
        reasons,
        home_teams.eq(away_teams),
        "identical_teams"
    )

    # Validate supported markets
    _add_validation_reason(
        reasons,
        ~dataframe["market_key"].isin(SUPPORTED_MARKETS),
        "unsupported_market"
    )

    # Validate outcome names
    valid_outcomes = (
        outcomes.eq(home_teams)
        | outcomes.eq(away_teams)
        | outcomes.eq(DRAW_OUTCOME.casefold())
    )

    _add_validation_reason(
        reasons,
        ~valid_outcomes.fillna(False),
        "invalid_outcome"
    )

    return reasons.ne("")


def _validate_market_groups(
    dataframe: pd.DataFrame,
    reasons: pd.Series,
    record_failure_mask: pd.Series
) -> pd.Series:
    """Validate consistency and completeness of odds markets."""

    market_failure_mask = pd.Series(
        False,
        index=dataframe.index,
        dtype=bool
    )

    groups = dataframe.groupby(
        ODDS_MARKET_GROUP_KEY,
        sort=False,
        dropna=False
    )

    for _, group in groups:
        group_mask = pd.Series(
            dataframe.index.isin(group.index),
            index=dataframe.index
        )

        home_teams = (
            group["home_team"].str.strip().str.casefold()
        )

        away_teams = (
            group["away_team"].str.strip().str.casefold()
        )

        outcomes = (
            group["outcome_name"].str.strip().str.casefold()
        )

        # Validate market metadata consistency
        inconsistent_market = (
            home_teams.nunique(dropna=False) != 1
            or away_teams.nunique(dropna=False) != 1
            or group["sport_key"].nunique(dropna=False) != 1
            or group["commence_time"].nunique(dropna=False) != 1
        )

        if inconsistent_market:
            _add_validation_reason(
                reasons,
                group_mask,
                "inconsistent_market"
            )

            market_failure_mask.loc[group.index] = True
            continue

        # Determine required outcomes
        required_outcomes = {
            home_teams.iloc[0],
            away_teams.iloc[0]
        }

        sport_key = group["sport_key"].iloc[0]

        if sport_key.startswith("soccer_"):
            required_outcomes.add(
                DRAW_OUTCOME.casefold()
            )

        # Identify valid outcomes
        valid_outcomes = set(
            outcomes.loc[
                ~record_failure_mask.loc[group.index]
            ]
        )

        # Detect duplicate semantic outcomes
        duplicate_outcomes = outcomes.duplicated().any()

        # Validate market completeness
        incomplete_market = (
            not required_outcomes.issubset(valid_outcomes)
            or record_failure_mask.loc[group.index].any()
            or duplicate_outcomes
        )

        if incomplete_market:
            _add_validation_reason(
                reasons,
                group_mask,
                "incomplete_market"
            )

            market_failure_mask.loc[group.index] = True

    return market_failure_mask


def validate_odds(
    odds: pd.DataFrame
) -> ValidationResult:
    """Validate cleaned Odds API records."""

    _validate_input(
        odds,
        ODDS_COLUMNS,
        ODDS_DTYPES
    )

    dataframe = (
        odds[ODDS_COLUMNS]
        .copy()
        .reset_index(drop=True)
    )

    reasons = pd.Series(
        "",
        index=dataframe.index,
        dtype="string"
    )

    # Record-level validation
    record_failure_mask = _validate_odds_records(
        dataframe,
        reasons
    )

    # Market-level validation
    market_failure_mask = _validate_market_groups(
        dataframe,
        reasons,
        record_failure_mask
    )

    return _build_validation_result(
        dataframe=dataframe,
        reasons=reasons,
        record_failure_mask=record_failure_mask,
        market_failure_mask=market_failure_mask
    )
