
import pandas as pd


def convert_to_utc(values: pd.Series) -> pd.Series:
    """Convert timestamp values to a UTC datetime Series.

    ISO 8601 timestamps with timezone offsets are converted
    to UTC. Timestamps without timezone information are
    assumed to represent UTC.

    Missing values are preserved as NaT.

    Args:
        values: Series containing timestamp values.

    Returns:
        Series with datetime64[ns, UTC] dtype.

    Raises:
        ValueError: If timestamp parsing fails.
    """
    return pd.to_datetime(
        values,
        format="ISO8601",
        utc=True,
        errors="raise"
    ).astype("datetime64[ns, UTC]")
