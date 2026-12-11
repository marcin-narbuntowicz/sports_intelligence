
import pandas as pd
from processing.type_conversion import convert_to_utc

ODDS_COLUMNS = [
    "event_id",
    "sport_key",
    "sport_title",
    "commence_time",
    "home_team",
    "away_team",
    "bookmaker_key",
    "bookmaker_title",
    "bookmaker_last_update",
    "market_key",
    "market_last_update",
    "outcome_name",
    "price"
]

ODDS_TIMESTAMP_COLUMNS = [
    "commence_time",
    "bookmaker_last_update",
    "market_last_update"
]

ODDS_DTYPES = {
    "event_id": "string",
    "sport_key": "string",
    "sport_title": "string",
    "commence_time": "datetime64[ns, UTC]",
    "home_team": "string",
    "away_team": "string",
    "bookmaker_key": "string",
    "bookmaker_title": "string",
    "bookmaker_last_update": "datetime64[ns, UTC]",
    "market_key": "string",
    "market_last_update": "datetime64[ns, UTC]",
    "outcome_name": "string",
    "price": "float64"
}


def normalize_odds(raw_odds: list[dict]) -> pd.DataFrame:
    """Normalize nested Odds API data into a typed DataFrame.

    Only h2h markets are included. Each output row represents
    one outcome price for an event, bookmaker and market.

    Args:
        raw_odds: List of raw Odds API event dictionaries.

    Returns:
        DataFrame with 13 columns and explicit data types.

    Raises:
        TypeError: If raw_odds is not a list.
        KeyError: If a required JSON field is missing.
        ValueError: If data type conversion fails.
    """
    if not isinstance(raw_odds, list):
        raise TypeError("raw_odds must be a list.")

    normalized_records = []

    for event in raw_odds:
        for bookmaker in event["bookmakers"]:
            for market in bookmaker["markets"]:

                if market["key"] != "h2h":
                    continue

                for outcome in market["outcomes"]:
                    normalized_records.append({
                        "event_id": event["id"],
                        "sport_key": event["sport_key"],
                        "sport_title": event["sport_title"],
                        "commence_time": event["commence_time"],
                        "home_team": event["home_team"],
                        "away_team": event["away_team"],
                        "bookmaker_key": bookmaker["key"],
                        "bookmaker_title": bookmaker["title"],
                        "bookmaker_last_update": bookmaker["last_update"],
                        "market_key": market["key"],
                        "market_last_update": market["last_update"],
                        "outcome_name": outcome["name"],
                        "price": outcome["price"]
                    })

    normalized_df = pd.DataFrame(
        normalized_records,
        columns=ODDS_COLUMNS
    )

    for column in ODDS_TIMESTAMP_COLUMNS:
        normalized_df[column] = convert_to_utc(
            normalized_df[column]
        )

    return normalized_df.astype(ODDS_DTYPES)
