
"""Cross-provider league mapping configuration."""

SPORTSDB_TO_ODDS_LEAGUE_MAPPING: dict[str, str] = {
    "4328": "soccer_epl",
    "4329": "soccer_efl_champ",
    "4330": "soccer_spl",
    "4331": "soccer_germany_bundesliga",
    "4332": "soccer_italy_serie_a",
    "4334": "soccer_france_ligue_one",
    "4335": "soccer_spain_la_liga",
    "4336": "soccer_greece_super_league",
    "4337": "soccer_netherlands_eredivisie",
    "4338": "soccer_belgium_first_div"
}


def get_odds_sport_key(league_id: str) -> str | None:
    """Return the Odds API sport key for a SportsDB league ID.

    Return None if the league is not supported.
    """
    if not isinstance(league_id, str):
        raise TypeError("league_id must be a string.")

    return SPORTSDB_TO_ODDS_LEAGUE_MAPPING.get(league_id)
