
import pandas as pd
from processing.type_conversion import convert_to_utc

SPORTSDB_COLUMN_MAPPING = {
    "idEvent": "event_id",
    "idLeague": "league_id",
    "strLeague": "league_name",
    "strSport": "sport",
    "strSeason": "season",
    "strHomeTeam": "home_team",
    "strAwayTeam": "away_team",
    "idHomeTeam": "home_team_id",
    "idAwayTeam": "away_team_id",
    "strTimestamp": "commence_time",
    "intRound": "round",
    "intHomeScore": "home_score",
    "intAwayScore": "away_score",
    "strStatus": "status",
    "strVenue": "venue",
    "strCountry": "country"
}


SPORTSDB_DTYPES = {
    "event_id": "string",
    "league_id": "string",
    "league_name": "string",
    "sport": "string",
    "season": "string",
    "home_team": "string",
    "away_team": "string",
    "home_team_id": "string",
    "away_team_id": "string",
    "commence_time": "datetime64[ns, UTC]",
    "round": "Int64",
    "home_score": "Int64",
    "away_score": "Int64",
    "status": "string",
    "venue": "string",
    "country": "string"
}


def normalize_matches(raw_matches: list[dict]) -> pd.DataFrame:
    """Normalize SportsDB events into a typed DataFrame.

    Each output row represents one sports event.
    Missing scores are preserved as nullable integers.

    SportsDB timestamps without timezone information are
    assumed to represent UTC based on observed source data.
    Local timestamp fields are not used.

    Args:
        raw_matches: List of raw SportsDB event dictionaries.

    Returns:
        DataFrame with 16 columns and explicit data types.

    Raises:
        TypeError: If raw_matches is not a list.
        KeyError: If a required source field is missing.
        ValueError: If data type conversion fails.
    """
    if not isinstance(raw_matches, list):
        raise TypeError("raw_matches must be a list.")

    normalized_records = []

    for event in raw_matches:
        normalized_records.append({
            target_column: event[source_column]
            for source_column, target_column
            in SPORTSDB_COLUMN_MAPPING.items()
        })

    normalized_df = pd.DataFrame(
        normalized_records,
        columns=list(SPORTSDB_COLUMN_MAPPING.values())
    )

    normalized_df["commence_time"] = convert_to_utc(
    normalized_df["commence_time"]
    )

    return normalized_df.astype(SPORTSDB_DTYPES)
