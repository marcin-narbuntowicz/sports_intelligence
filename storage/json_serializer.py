"""Convert Python, Pandas and NumPy data into JSON-compatible values."""

import math
from datetime import datetime, timezone

import numpy as np
import pandas as pd


def _serialize_dataframe(data: pd.DataFrame) -> list[dict]:
    """Convert a DataFrame into JSON-compatible records."""

    if not data.columns.is_unique:
        raise ValueError(
            "DataFrame contains duplicate column names."
        )

    if not all(
        isinstance(column, str)
        for column in data.columns
    ):
        raise TypeError(
            "DataFrame column names must be strings."
        )

    records = data.to_dict(orient="records")

    return [
        serialize_to_json_compatible(record)
        for record in records
    ]


def _serialize_datetime(
    value: datetime | pd.Timestamp
) -> str:
    """Convert a timezone-aware datetime to UTC ISO 8601."""

    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(
            "Datetime values must be timezone-aware."
        )

    return value.astimezone(timezone.utc).isoformat()


def _serialize_float(value: float) -> float | None:
    """Convert missing floats and reject infinite values."""

    if math.isnan(value):
        return None

    if not math.isfinite(value):
        raise ValueError(
            "Infinite values are not valid JSON numbers."
        )

    return value


def _serialize_dictionary(data: dict) -> dict:
    """Recursively serialize dictionary values."""

    result = {}

    for key, value in data.items():

        if not isinstance(key, str):
            raise TypeError(
                "JSON dictionary keys must be strings."
            )

        result[key] = serialize_to_json_compatible(value)

    return result


def serialize_to_json_compatible(data: object) -> object:
    """Convert supported data into JSON-compatible Python values.

    Missing values are converted to None.
    Timezone-aware datetimes are converted to UTC ISO 8601.
    DataFrames are converted to lists of records.

    Raises:
        TypeError: If an unsupported type is encountered.
        ValueError: If a value cannot be represented safely.

    The input data is not modified.
    """

    if data is None or data is pd.NA or data is pd.NaT:
        return None

    if isinstance(data, pd.DataFrame):
        return _serialize_dataframe(data)

    if isinstance(data, dict):
        return _serialize_dictionary(data)

    if isinstance(data, list):
        return [
            serialize_to_json_compatible(item)
            for item in data
        ]

    if isinstance(data, (pd.Timestamp, datetime)):
        return _serialize_datetime(data)

    if isinstance(data, (bool, np.bool_)):
        return bool(data)

    if isinstance(data, (int, np.integer)):
        return int(data)

    if isinstance(data, (float, np.floating)):
        return _serialize_float(float(data))

    if isinstance(data, str):
        return str(data)

    raise TypeError(
        f"Unsupported serialization type: "
        f"{type(data).__name__}"
    )
