
"""Cross-provider event matching for SportsDB and Odds API."""

from dataclasses import dataclass

import pandas as pd

from config.settings import EventMatchingConfig
from config.league_mapping import get_odds_sport_key
from processing.team_normalizer import normalize_team_name


SPORTSDB_EVENT_COLUMNS = [
    "event_id",
    "league_id",
    "league_name",
    "home_team",
    "away_team",
    "commence_time"
]


ODDS_EVENT_COLUMNS = [
    "event_id",
    "sport_key",
    "home_team",
    "away_team",
    "commence_time"
]


MATCHING_KEY = [
    "sport_key",
    "normalized_home_team",
    "normalized_away_team"
]


MATCHED_DTYPES = {
    "sportsdb_event_id": "string",
    "odds_event_id": "string",
    "league_id": "string",
    "sport_key": "string",
    "sportsdb_home_team": "string",
    "sportsdb_away_team": "string",
    "odds_home_team": "string",
    "odds_away_team": "string",
    "sportsdb_commence_time": "datetime64[ns, UTC]",
    "odds_commence_time": "datetime64[ns, UTC]",
    "timestamp_difference_seconds": "float64",
    "matching_method": "string"
}


MATCHED_COLUMNS = list(MATCHED_DTYPES)


REASON_UNSUPPORTED_LEAGUE = "unsupported_league"
REASON_NO_LEAGUE_COVERAGE = "no_league_coverage"
REASON_NO_MATCHING_EVENT = "no_matching_event"
REASON_MULTIPLE_CANDIDATES = "multiple_candidates"
REASON_INCONSISTENT_CONFLICT = "inconsistent_candidate_conflict"
REASON_INCONSISTENT_METADATA = "inconsistent_event_metadata"


@dataclass
class EventMatchingStats:
    """Event-level statistics for cross-provider matching."""

    sportsdb_events: int
    odds_events: int

    matched_events: int

    unmatched_sportsdb_events: int
    unmatched_odds_events: int

    ambiguous_sportsdb_events: int
    ambiguous_odds_events: int

    inconsistent_sportsdb_events: int
    inconsistent_odds_events: int


SPORTSDB_EVENT_DTYPES = {
    "event_id": "string",
    "league_id": "string",
    "league_name": "string",
    "home_team": "string",
    "away_team": "string",
    "commence_time": "datetime64[ns, UTC]"
}


ODDS_EVENT_DTYPES = {
    "event_id": "string",
    "sport_key": "string",
    "home_team": "string",
    "away_team": "string",
    "commence_time": "datetime64[ns, UTC]"
}


SPORTSDB_CRITICAL_COLUMNS = [
    "event_id",
    "league_id",
    "home_team",
    "away_team",
    "commence_time"
]


ODDS_CRITICAL_COLUMNS = ODDS_EVENT_COLUMNS.copy()


@dataclass
class EventMatchingResult:
    """Structured result of cross-provider event matching."""

    matched: pd.DataFrame

    unmatched_matches: pd.DataFrame
    unmatched_odds: pd.DataFrame

    ambiguous_matches: pd.DataFrame
    ambiguous_odds: pd.DataFrame

    inconsistent_matches: pd.DataFrame
    inconsistent_odds: pd.DataFrame

    stats: EventMatchingStats


@dataclass
class _PreparedMatchingData:
    """Internal data required for event matching resolution."""

    sportsdb_events: pd.DataFrame
    odds_events: pd.DataFrame

    inconsistent_matches: pd.DataFrame
    inconsistent_odds: pd.DataFrame

    candidates: pd.DataFrame


def _validate_event_input(
    dataframe: pd.DataFrame,
    expected_dtypes: dict[str, str],
    critical_columns: list[str],
    source_name: str
) -> None:
    """Validate the input contract required for event matching."""
    if not isinstance(dataframe, pd.DataFrame):
        raise TypeError(
            f"{source_name} input must be a pandas DataFrame."
        )

    if not dataframe.columns.is_unique:
        raise ValueError(
            f"{source_name} input contains duplicate columns."
        )

    missing_columns = (
        set(expected_dtypes) - set(dataframe.columns)
    )

    if missing_columns:
        raise ValueError(
            f"{source_name} input is missing required columns: "
            f"{sorted(missing_columns)}"
        )

    for column, expected_dtype in expected_dtypes.items():
        actual_dtype = str(dataframe[column].dtype)

        if actual_dtype != expected_dtype:
            raise TypeError(
                f"{source_name} column '{column}' must have "
                f"dtype '{expected_dtype}', "
                f"received '{actual_dtype}'."
            )

    for column in critical_columns:
        if dataframe[column].isna().any():
            raise ValueError(
                f"{source_name} column '{column}' "
                "contains missing values."
            )

        if expected_dtypes[column] == "string":
            if dataframe[column].str.strip().eq("").any():
                raise ValueError(
                    f"{source_name} column '{column}' "
                    "contains blank values."
                )


def _validate_timestamp_tolerance(
    timestamp_tolerance_minutes: int
) -> None:
    """Validate the configured timestamp matching tolerance."""
    if (
        isinstance(timestamp_tolerance_minutes, bool)
        or not isinstance(timestamp_tolerance_minutes, int)
    ):
        raise TypeError(
            "timestamp_tolerance_minutes must be an integer."
        )

    if timestamp_tolerance_minutes < 0:
        raise ValueError(
            "timestamp_tolerance_minutes must be non-negative."
        )


def _extract_events(
    dataframe: pd.DataFrame,
    event_columns: list[str]
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Extract unique events and isolate inconsistent metadata.

    Identical event-level records are collapsed.
    Events with conflicting metadata for the same event ID
    are separated from consistent events.

    Returns:
        A tuple containing consistent events and
        inconsistent event records.
    """
    events = (
        dataframe.loc[:, event_columns]
        .copy()
        .drop_duplicates()
        .reset_index(drop=True)
    )

    inconsistent_mask = events["event_id"].duplicated(
        keep=False
    )

    consistent_events = (
        events.loc[~inconsistent_mask]
        .copy()
        .reset_index(drop=True)
    )

    inconsistent_events = (
        events.loc[inconsistent_mask]
        .copy()
        .reset_index(drop=True)
    )

    return consistent_events, inconsistent_events


def _add_normalized_team_names(
    events: pd.DataFrame
) -> pd.DataFrame:
    """Add canonical team names without modifying input data."""
    canonical_events = events.copy()

    canonical_events["normalized_home_team"] = (
        canonical_events["home_team"]
        .map(normalize_team_name)
        .astype("string")
    )

    canonical_events["normalized_away_team"] = (
        canonical_events["away_team"]
        .map(normalize_team_name)
        .astype("string")
    )

    return canonical_events


def _prepare_sportsdb_events(
    events: pd.DataFrame
) -> pd.DataFrame:
    """Prepare SportsDB events for cross-provider matching."""
    canonical_events = _add_normalized_team_names(events)

    canonical_events["sport_key"] = (
        canonical_events["league_id"]
        .map(get_odds_sport_key)
        .astype("string")
    )

    return canonical_events


def _prepare_odds_events(
    events: pd.DataFrame
) -> pd.DataFrame:
    """Prepare Odds API events for cross-provider matching."""
    return _add_normalized_team_names(events)


def _generate_candidates(
    sportsdb_events: pd.DataFrame,
    odds_events: pd.DataFrame
) -> pd.DataFrame:
    """Generate potential cross-provider event matches.

    Events are joined using the canonical league,
    home team and away team.

    Multiple candidates are preserved for later
    timestamp filtering and ambiguity resolution.
    """
    supported_sportsdb_events = sportsdb_events.loc[
        sportsdb_events["sport_key"].notna()
    ].copy()

    candidates = pd.merge(
        supported_sportsdb_events,
        odds_events,
        on=MATCHING_KEY,
        how="inner",
        suffixes=("_sportsdb", "_odds"),
        validate="many_to_many",
        sort=False
    )

    return candidates.reset_index(drop=True)


def _filter_candidates_by_timestamp(
    candidates: pd.DataFrame,
    timestamp_tolerance_minutes: int
) -> pd.DataFrame:
    """Retain candidates within the configured timestamp tolerance.

    Timestamp differences are absolute and expressed in seconds.
    The tolerance boundary is inclusive.
    """
    filtered_candidates = candidates.copy()

    timestamp_difference = (
        filtered_candidates["commence_time_sportsdb"]
        - filtered_candidates["commence_time_odds"]
    )

    filtered_candidates["timestamp_difference_seconds"] = (
        timestamp_difference
        .abs()
        .dt.total_seconds()
        .astype("float64")
    )

    tolerance_seconds = timestamp_tolerance_minutes * 60

    valid_timestamp_mask = (
        filtered_candidates["timestamp_difference_seconds"]
        <= tolerance_seconds
    )

    return (
        filtered_candidates.loc[valid_timestamp_mask]
        .copy()
        .reset_index(drop=True)
    )


def _prepare_matching_data(
    matches: pd.DataFrame,
    odds: pd.DataFrame,
    timestamp_tolerance_minutes: int
) -> _PreparedMatchingData:
    """Validate and prepare data for event matching resolution."""

    _validate_timestamp_tolerance(
        timestamp_tolerance_minutes
    )

    _validate_event_input(
        matches,
        SPORTSDB_EVENT_DTYPES,
        SPORTSDB_CRITICAL_COLUMNS,
        "SportsDB"
    )

    _validate_event_input(
        odds,
        ODDS_EVENT_DTYPES,
        ODDS_CRITICAL_COLUMNS,
        "Odds API"
    )

    sportsdb_events, inconsistent_matches = (
        _extract_events(
            matches,
            SPORTSDB_EVENT_COLUMNS
        )
    )

    odds_events, inconsistent_odds = (
        _extract_events(
            odds,
            ODDS_EVENT_COLUMNS
        )
    )

    sportsdb_events = _prepare_sportsdb_events(
        sportsdb_events
    )

    odds_events = _prepare_odds_events(
        odds_events
    )

    candidates = _generate_candidates(
        sportsdb_events,
        odds_events
    )

    candidates = _filter_candidates_by_timestamp(
        candidates,
        timestamp_tolerance_minutes
    )

    return _PreparedMatchingData(
        sportsdb_events=sportsdb_events,
        odds_events=odds_events,
        inconsistent_matches=inconsistent_matches,
        inconsistent_odds=inconsistent_odds,
        candidates=candidates
    )


def _resolve_candidate_ambiguity(
    candidates: pd.DataFrame
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Separate one-to-one candidates from ambiguous candidates.

    A candidate is unambiguous only when both provider
    event IDs occur exactly once in the candidate dataset.

    Returns:
        A tuple containing unambiguous candidates
        and ambiguous candidate pairs.
    """
    sportsdb_ambiguity_mask = (
        candidates["event_id_sportsdb"]
        .duplicated(keep=False)
    )

    odds_ambiguity_mask = (
        candidates["event_id_odds"]
        .duplicated(keep=False)
    )

    ambiguity_mask = (
        sportsdb_ambiguity_mask
        | odds_ambiguity_mask
    )

    unambiguous_candidates = (
        candidates.loc[~ambiguity_mask]
        .copy()
        .reset_index(drop=True)
    )

    ambiguous_candidates = (
        candidates.loc[ambiguity_mask]
        .copy()
        .reset_index(drop=True)
    )

    return unambiguous_candidates, ambiguous_candidates


def _find_inconsistent_candidate_conflicts(
    prepared: _PreparedMatchingData,
    timestamp_tolerance_minutes: int
) -> tuple[set[str], set[str]]:
    """Identify consistent events affected by inconsistent candidates."""

    inconsistent_sportsdb = _prepare_sportsdb_events(
        prepared.inconsistent_matches
    )

    inconsistent_odds = _prepare_odds_events(
        prepared.inconsistent_odds
    )

    sportsdb_conflicts = _generate_candidates(
        prepared.sportsdb_events,
        inconsistent_odds
    )

    sportsdb_conflicts = _filter_candidates_by_timestamp(
        sportsdb_conflicts,
        timestamp_tolerance_minutes
    )

    odds_conflicts = _generate_candidates(
        inconsistent_sportsdb,
        prepared.odds_events
    )

    odds_conflicts = _filter_candidates_by_timestamp(
        odds_conflicts,
        timestamp_tolerance_minutes
    )

    affected_sportsdb_ids = set(
        sportsdb_conflicts["event_id_sportsdb"]
    )

    affected_odds_ids = set(
        odds_conflicts["event_id_odds"]
    )

    return affected_sportsdb_ids, affected_odds_ids


def _block_inconsistent_candidates(
    candidates: pd.DataFrame,
    affected_sportsdb_ids: set[str],
    affected_odds_ids: set[str]
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Block candidate pairs affected by inconsistent events."""

    conflict_mask = (
        candidates["event_id_sportsdb"].isin(
            affected_sportsdb_ids
        )
        | candidates["event_id_odds"].isin(
            affected_odds_ids
        )
    )

    unaffected_candidates = (
        candidates.loc[~conflict_mask]
        .copy()
        .reset_index(drop=True)
    )

    blocked_candidates = (
        candidates.loc[conflict_mask]
        .copy()
        .reset_index(drop=True)
    )

    return unaffected_candidates, blocked_candidates


def _determine_matching_method(
    sportsdb_home_team: str,
    sportsdb_away_team: str,
    odds_home_team: str,
    odds_away_team: str
) -> str:
    """Determine how the team names were matched."""

    if (
        sportsdb_home_team == odds_home_team
        and sportsdb_away_team == odds_away_team
    ):
        return "exact"

    normalized_sportsdb_home = normalize_team_name(
        sportsdb_home_team,
        aliases={}
    )

    normalized_sportsdb_away = normalize_team_name(
        sportsdb_away_team,
        aliases={}
    )

    normalized_odds_home = normalize_team_name(
        odds_home_team,
        aliases={}
    )

    normalized_odds_away = normalize_team_name(
        odds_away_team,
        aliases={}
    )

    if (
        normalized_sportsdb_home == normalized_odds_home
        and normalized_sportsdb_away == normalized_odds_away
    ):
        return "normalized"

    return "alias"


def _build_matched_dataframe(
    candidates: pd.DataFrame
) -> pd.DataFrame:
    """Build the final cross-provider event mapping table."""

    matched = candidates.rename(
        columns={
            "event_id_sportsdb": "sportsdb_event_id",
            "event_id_odds": "odds_event_id",
            "home_team_sportsdb": "sportsdb_home_team",
            "away_team_sportsdb": "sportsdb_away_team",
            "home_team_odds": "odds_home_team",
            "away_team_odds": "odds_away_team",
            "commence_time_sportsdb": "sportsdb_commence_time",
            "commence_time_odds": "odds_commence_time"
        }
    ).copy()

    matched["matching_method"] = [
        _determine_matching_method(
            sportsdb_home_team,
            sportsdb_away_team,
            odds_home_team,
            odds_away_team
        )
        for (
            sportsdb_home_team,
            sportsdb_away_team,
            odds_home_team,
            odds_away_team
        ) in zip(
            matched["sportsdb_home_team"],
            matched["sportsdb_away_team"],
            matched["odds_home_team"],
            matched["odds_away_team"],
            strict=True
        )
    ]

    return (
        matched.loc[:, MATCHED_COLUMNS]
        .astype(MATCHED_DTYPES)
        .reset_index(drop=True)
    )


def _build_diagnostic_dataframe(
    events: pd.DataFrame,
    reasons: pd.Series,
    event_columns: list[str]
) -> pd.DataFrame:
    """Build an event-level diagnostic DataFrame."""

    diagnostic_mask = reasons.ne("")

    diagnostics = events.loc[
        diagnostic_mask,
        event_columns
    ].copy()

    diagnostics["reason"] = (
        reasons.loc[diagnostic_mask]
        .astype("string")
    )

    return diagnostics.reset_index(drop=True)


def _build_ambiguous_dataframe(
    events: pd.DataFrame,
    multiple_candidate_ids: set[str],
    inconsistent_conflict_ids: set[str],
    event_columns: list[str]
) -> pd.DataFrame:
    """Build diagnostics for ambiguous events."""

    reasons = pd.Series(
        "",
        index=events.index,
        dtype="string"
    )

    multiple_mask = events["event_id"].isin(
        multiple_candidate_ids
    )

    conflict_mask = events["event_id"].isin(
        inconsistent_conflict_ids
    )

    reasons.loc[multiple_mask] = (
        REASON_MULTIPLE_CANDIDATES
    )

    reasons.loc[conflict_mask & ~multiple_mask] = (
        REASON_INCONSISTENT_CONFLICT
    )

    reasons.loc[conflict_mask & multiple_mask] = (
        REASON_MULTIPLE_CANDIDATES
        + ";"
        + REASON_INCONSISTENT_CONFLICT
    )

    return _build_diagnostic_dataframe(
        events,
        reasons,
        event_columns
    )


def _build_unmatched_dataframe(
    events: pd.DataFrame,
    matched_ids: set[str],
    ambiguous_ids: set[str],
    counterpart_sport_keys: set[str],
    event_columns: list[str]
) -> pd.DataFrame:
    """Build diagnostics for unmatched consistent events."""

    excluded_ids = matched_ids | ambiguous_ids

    unmatched_events = events.loc[
        ~events["event_id"].isin(excluded_ids)
    ].copy()

    reasons = pd.Series(
        REASON_NO_MATCHING_EVENT,
        index=unmatched_events.index,
        dtype="string"
    )

    unsupported_mask = (
        unmatched_events["sport_key"].isna()
    )

    no_coverage_mask = (
        ~unsupported_mask
        & ~unmatched_events["sport_key"].isin(
            counterpart_sport_keys
        )
    )

    reasons.loc[no_coverage_mask] = (
        REASON_NO_LEAGUE_COVERAGE
    )

    reasons.loc[unsupported_mask] = (
        REASON_UNSUPPORTED_LEAGUE
    )

    return _build_diagnostic_dataframe(
        unmatched_events,
        reasons,
        event_columns
    )


def _build_inconsistent_dataframe(
    events: pd.DataFrame,
    event_columns: list[str]
) -> pd.DataFrame:
    """Preserve inconsistent event metadata for diagnostics."""

    reasons = pd.Series(
        REASON_INCONSISTENT_METADATA,
        index=events.index,
        dtype="string"
    )

    return _build_diagnostic_dataframe(
        events,
        reasons,
        event_columns
    )


def _validate_event_reconciliation(
    input_ids: set[str],
    matched_ids: set[str],
    unmatched_ids: set[str],
    ambiguous_ids: set[str],
    inconsistent_ids: set[str],
    source_name: str
) -> None:
    """Ensure complete and mutually exclusive event classification."""

    classified_ids = (
        matched_ids
        | unmatched_ids
        | ambiguous_ids
        | inconsistent_ids
    )

    classified_count = (
        len(matched_ids)
        + len(unmatched_ids)
        + len(ambiguous_ids)
        + len(inconsistent_ids)
    )

    if classified_count != len(classified_ids):
        raise RuntimeError(
            f"{source_name} event reconciliation failed: "
            "overlapping result categories."
        )

    if classified_ids != input_ids:
        missing_ids = input_ids - classified_ids
        unexpected_ids = classified_ids - input_ids

        raise RuntimeError(
            f"{source_name} event reconciliation failed: "
            f"{len(missing_ids)} missing event IDs, "
            f"{len(unexpected_ids)} unexpected event IDs."
        )


def _validate_matched_uniqueness(
    matched: pd.DataFrame
) -> None:
    """Ensure that accepted event mappings are one-to-one."""

    if not matched["sportsdb_event_id"].is_unique:
        raise RuntimeError(
            "Event matching integrity failed: "
            "duplicate matched SportsDB event IDs."
        )

    if not matched["odds_event_id"].is_unique:
        raise RuntimeError(
            "Event matching integrity failed: "
            "duplicate matched Odds API event IDs."
        )


def _build_matching_stats(
    matches: pd.DataFrame,
    odds: pd.DataFrame,
    matched: pd.DataFrame,
    unmatched_matches: pd.DataFrame,
    unmatched_odds: pd.DataFrame,
    ambiguous_matches: pd.DataFrame,
    ambiguous_odds: pd.DataFrame,
    inconsistent_matches: pd.DataFrame,
    inconsistent_odds: pd.DataFrame
) -> EventMatchingStats:
    """Build event-level statistics and validate reconciliation."""

    _validate_matched_uniqueness(matched)

    sportsdb_ids = set(matches["event_id"])
    odds_ids = set(odds["event_id"])

    matched_sportsdb_ids = set(
        matched["sportsdb_event_id"]
    )

    matched_odds_ids = set(
        matched["odds_event_id"]
    )

    unmatched_sportsdb_ids = set(
        unmatched_matches["event_id"]
    )

    unmatched_odds_ids = set(
        unmatched_odds["event_id"]
    )

    ambiguous_sportsdb_ids = set(
        ambiguous_matches["event_id"]
    )

    ambiguous_odds_ids = set(
        ambiguous_odds["event_id"]
    )

    inconsistent_sportsdb_ids = set(
        inconsistent_matches["event_id"]
    )

    inconsistent_odds_ids = set(
        inconsistent_odds["event_id"]
    )

    _validate_event_reconciliation(
        input_ids=sportsdb_ids,
        matched_ids=matched_sportsdb_ids,
        unmatched_ids=unmatched_sportsdb_ids,
        ambiguous_ids=ambiguous_sportsdb_ids,
        inconsistent_ids=inconsistent_sportsdb_ids,
        source_name="SportsDB"
    )

    _validate_event_reconciliation(
        input_ids=odds_ids,
        matched_ids=matched_odds_ids,
        unmatched_ids=unmatched_odds_ids,
        ambiguous_ids=ambiguous_odds_ids,
        inconsistent_ids=inconsistent_odds_ids,
        source_name="Odds API"
    )

    return EventMatchingStats(
        sportsdb_events=len(sportsdb_ids),
        odds_events=len(odds_ids),
        matched_events=len(matched),
        unmatched_sportsdb_events=len(
            unmatched_sportsdb_ids
        ),
        unmatched_odds_events=len(
            unmatched_odds_ids
        ),
        ambiguous_sportsdb_events=len(
            ambiguous_sportsdb_ids
        ),
        ambiguous_odds_events=len(
            ambiguous_odds_ids
        ),
        inconsistent_sportsdb_events=len(
            inconsistent_sportsdb_ids
        ),
        inconsistent_odds_events=len(
            inconsistent_odds_ids
        )
    )


def match_events(
    matches: pd.DataFrame,
    odds: pd.DataFrame,
    timestamp_tolerance_minutes: int = (
        EventMatchingConfig.DEFAULT_TIMESTAMP_TOLERANCE_MINUTES
    )
) -> EventMatchingResult:
    """Match SportsDB events with Odds API events.

    Matching is based on league mapping, canonical team
    names and configurable timestamp tolerance.

    Only unambiguous one-to-one mappings are accepted.
    Inconsistent events may block otherwise valid candidates.

    Input DataFrames are not modified.
    """

    # 1. Prepare event matching data

    prepared = _prepare_matching_data(
        matches,
        odds,
        timestamp_tolerance_minutes
    )

    # 2. Resolve standard candidate ambiguity

    unambiguous_candidates, ambiguous_candidates = (
        _resolve_candidate_ambiguity(
            prepared.candidates
        )
    )

    # 3. Detect conflicts with inconsistent events

    affected_sportsdb_ids, affected_odds_ids = (
        _find_inconsistent_candidate_conflicts(
            prepared,
            timestamp_tolerance_minutes
        )
    )

    accepted_candidates, blocked_candidates = (
        _block_inconsistent_candidates(
            unambiguous_candidates,
            affected_sportsdb_ids,
            affected_odds_ids
        )
    )

    # 4. Build accepted event mappings

    matched = _build_matched_dataframe(
        accepted_candidates
    )

    matched_sportsdb_ids = set(
        matched["sportsdb_event_id"]
    )

    matched_odds_ids = set(
        matched["odds_event_id"]
    )

    # 5. Identify ambiguous event IDs

    multiple_sportsdb_ids = set(
        ambiguous_candidates["event_id_sportsdb"]
    )

    multiple_odds_ids = set(
        ambiguous_candidates["event_id_odds"]
    )

    conflict_sportsdb_ids = (
        affected_sportsdb_ids
        | set(blocked_candidates["event_id_sportsdb"])
    )

    conflict_odds_ids = (
        affected_odds_ids
        | set(blocked_candidates["event_id_odds"])
    )

    ambiguous_sportsdb_ids = (
        multiple_sportsdb_ids
        | conflict_sportsdb_ids
    )

    ambiguous_odds_ids = (
        multiple_odds_ids
        | conflict_odds_ids
    )

    # 6. Build ambiguous event diagnostics

    ambiguous_matches = _build_ambiguous_dataframe(
        prepared.sportsdb_events,
        multiple_sportsdb_ids,
        conflict_sportsdb_ids,
        SPORTSDB_EVENT_COLUMNS
    )

    ambiguous_odds = _build_ambiguous_dataframe(
        prepared.odds_events,
        multiple_odds_ids,
        conflict_odds_ids,
        ODDS_EVENT_COLUMNS
    )

    # 7. Determine counterpart league coverage

    sportsdb_sport_keys = set(
        matches["league_id"]
        .map(get_odds_sport_key)
        .dropna()
    )

    odds_sport_keys = set(
        odds["sport_key"].dropna()
    )

    # 8. Build unmatched event diagnostics

    unmatched_matches = _build_unmatched_dataframe(
        prepared.sportsdb_events,
        matched_sportsdb_ids,
        ambiguous_sportsdb_ids,
        odds_sport_keys,
        SPORTSDB_EVENT_COLUMNS
    )

    unmatched_odds = _build_unmatched_dataframe(
        prepared.odds_events,
        matched_odds_ids,
        ambiguous_odds_ids,
        sportsdb_sport_keys,
        ODDS_EVENT_COLUMNS
    )

    # 9. Build inconsistent event diagnostics

    inconsistent_matches = _build_inconsistent_dataframe(
        prepared.inconsistent_matches,
        SPORTSDB_EVENT_COLUMNS
    )

    inconsistent_odds = _build_inconsistent_dataframe(
        prepared.inconsistent_odds,
        ODDS_EVENT_COLUMNS
    )

    # 10. Build statistics and validate reconciliation

    stats = _build_matching_stats(
        matches=matches,
        odds=odds,
        matched=matched,
        unmatched_matches=unmatched_matches,
        unmatched_odds=unmatched_odds,
        ambiguous_matches=ambiguous_matches,
        ambiguous_odds=ambiguous_odds,
        inconsistent_matches=inconsistent_matches,
        inconsistent_odds=inconsistent_odds
    )

    # 11. Return complete matching result

    return EventMatchingResult(
        matched=matched,
        unmatched_matches=unmatched_matches,
        unmatched_odds=unmatched_odds,
        ambiguous_matches=ambiguous_matches,
        ambiguous_odds=ambiguous_odds,
        inconsistent_matches=inconsistent_matches,
        inconsistent_odds=inconsistent_odds,
        stats=stats
    )
