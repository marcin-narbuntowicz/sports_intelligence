
"""Team name normalization for cross-provider event matching."""

import unicodedata


TEAM_ALIASES: dict[str, str] = {}


def _normalize_text(team_name: str) -> str:
    """Normalize Unicode, case and whitespace in a team name."""
    if not isinstance(team_name, str):
        raise TypeError("team_name must be a string.")

    normalized_name = unicodedata.normalize(
        "NFKC",
        team_name
    )

    normalized_name = normalized_name.casefold()

    normalized_name = " ".join(
        normalized_name.split()
    )

    if not normalized_name:
        raise ValueError("team_name must not be empty.")

    return normalized_name


def normalize_team_name(
    team_name: str,
    aliases: dict[str, str] | None = None
) -> str:
    """Return a canonical team name for event matching.

    Alias keys must use normalized team names.
    Alias values are normalized before being returned.
    Original input values are not modified.
    """
    normalized_name = _normalize_text(team_name)

    active_aliases = (
        TEAM_ALIASES
        if aliases is None
        else aliases
    )

    canonical_name = active_aliases.get(
        normalized_name,
        normalized_name
    )

    return _normalize_text(canonical_name)
