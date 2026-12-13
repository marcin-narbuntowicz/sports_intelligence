
"""Unit tests for JSON-compatible data serialization."""

import copy
import json
import unittest
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

from storage.json_serializer import serialize_to_json_compatible


class TestJSONSerializer(unittest.TestCase):

    # ---------------------------------------------------------
    # Python primitive types
    # ---------------------------------------------------------

    def test_serialize_string(self):
        result = serialize_to_json_compatible("Fulham")

        self.assertEqual(result, "Fulham")
        self.assertIs(type(result), str)

    def test_serialize_integer(self):
        result = serialize_to_json_compatible(123)

        self.assertEqual(result, 123)
        self.assertIs(type(result), int)

    def test_serialize_float(self):
        result = serialize_to_json_compatible(1.85)

        self.assertEqual(result, 1.85)
        self.assertIs(type(result), float)

    def test_serialize_true(self):
        result = serialize_to_json_compatible(True)

        self.assertIs(result, True)

    def test_serialize_false(self):
        result = serialize_to_json_compatible(False)

        self.assertIs(result, False)

    def test_serialize_unicode_string(self):
        result = serialize_to_json_compatible(
            "Śląsk Wrocław – Málaga"
        )

        self.assertEqual(result, "Śląsk Wrocław – Málaga")

    # ---------------------------------------------------------
    # NumPy scalar types
    # ---------------------------------------------------------

    def test_serialize_numpy_integer(self):
        result = serialize_to_json_compatible(np.int64(123))

        self.assertEqual(result, 123)
        self.assertIs(type(result), int)

    def test_serialize_numpy_float(self):
        result = serialize_to_json_compatible(np.float64(1.85))

        self.assertEqual(result, 1.85)
        self.assertIs(type(result), float)

    def test_serialize_numpy_boolean(self):
        result = serialize_to_json_compatible(np.bool_(True))

        self.assertIs(result, True)

    def test_serialize_numpy_unsigned_integer(self):
        result = serialize_to_json_compatible(np.uint64(123))

        self.assertEqual(result, 123)
        self.assertIs(type(result), int)

    # ---------------------------------------------------------
    # Missing values
    # ---------------------------------------------------------

    def test_serialize_none(self):
        self.assertIsNone(
            serialize_to_json_compatible(None)
        )

    def test_serialize_pandas_na(self):
        self.assertIsNone(
            serialize_to_json_compatible(pd.NA)
        )

    def test_serialize_pandas_nat(self):
        self.assertIsNone(
            serialize_to_json_compatible(pd.NaT)
        )

    def test_serialize_nan(self):
        self.assertIsNone(
            serialize_to_json_compatible(np.nan)
        )

    # ---------------------------------------------------------
    # Invalid numeric values
    # ---------------------------------------------------------

    def test_reject_positive_infinity(self):
        with self.assertRaises(ValueError):
            serialize_to_json_compatible(float("inf"))

    def test_reject_negative_infinity(self):
        with self.assertRaises(ValueError):
            serialize_to_json_compatible(float("-inf"))

    # ---------------------------------------------------------
    # Datetime serialization
    # ---------------------------------------------------------

    def test_serialize_utc_datetime(self):
        value = datetime(
            2026, 12, 12, 15, 0,
            tzinfo=timezone.utc
        )

        result = serialize_to_json_compatible(value)

        self.assertEqual(
            result,
            "2026-12-12T15:00:00+00:00"
        )

    def test_serialize_utc_pandas_timestamp(self):
        value = pd.Timestamp("2026-12-12T15:00:00Z")

        result = serialize_to_json_compatible(value)

        self.assertEqual(
            result,
            "2026-12-12T15:00:00+00:00"
        )

    def test_convert_non_utc_datetime_to_utc(self):
        value = datetime(
            2026, 12, 12, 16, 0,
            tzinfo=timezone(timedelta(hours=1))
        )

        result = serialize_to_json_compatible(value)

        self.assertEqual(
            result,
            "2026-12-12T15:00:00+00:00"
        )

    def test_reject_naive_datetime(self):
        value = datetime(2026, 12, 12, 15, 0)

        with self.assertRaises(ValueError):
            serialize_to_json_compatible(value)

    def test_reject_naive_pandas_timestamp(self):
        value = pd.Timestamp("2026-12-12T15:00:00")

        with self.assertRaises(ValueError):
            serialize_to_json_compatible(value)

    # ---------------------------------------------------------
    # Nested data structures
    # ---------------------------------------------------------

    def test_serialize_dictionary(self):
        data = {
            "event_id": "001",
            "price": np.float64(1.85),
            "score": pd.NA
        }

        result = serialize_to_json_compatible(data)

        self.assertEqual(
            result,
            {
                "event_id": "001",
                "price": 1.85,
                "score": None
            }
        )

    def test_serialize_list(self):
        data = [
            np.int64(1),
            np.float64(1.85),
            np.bool_(True),
            pd.NA
        ]

        result = serialize_to_json_compatible(data)

        self.assertEqual(result, [1, 1.85, True, None])
        self.assertIs(type(result[2]), bool)

    def test_serialize_nested_structures(self):
        data = {
            "events": [
                {
                    "event_id": "001",
                    "odds": [
                        {
                            "price": np.float64(1.85),
                            "score": pd.NA
                        }
                    ]
                }
            ]
        }

        expected = {
            "events": [
                {
                    "event_id": "001",
                    "odds": [
                        {
                            "price": 1.85,
                            "score": None
                        }
                    ]
                }
            ]
        }

        self.assertEqual(
            serialize_to_json_compatible(data),
            expected
        )

    def test_serialize_empty_dictionary(self):
        self.assertEqual(
            serialize_to_json_compatible({}),
            {}
        )

    def test_serialize_empty_list(self):
        self.assertEqual(
            serialize_to_json_compatible([]),
            []
        )

    # ---------------------------------------------------------
    # DataFrame serialization
    # ---------------------------------------------------------

    def test_serialize_dataframe_records(self):
        dataframe = pd.DataFrame({
            "event_id": ["001", "002"],
            "home_team": ["Fulham", "Arsenal"],
            "price": [1.85, 1.45]
        })

        expected = [
            {
                "event_id": "001",
                "home_team": "Fulham",
                "price": 1.85
            },
            {
                "event_id": "002",
                "home_team": "Arsenal",
                "price": 1.45
            }
        ]

        self.assertEqual(
            serialize_to_json_compatible(dataframe),
            expected
        )

    def test_serialize_empty_dataframe(self):
        dataframe = pd.DataFrame(
            columns=["event_id", "price"]
        )

        self.assertEqual(
            serialize_to_json_compatible(dataframe),
            []
        )

    def test_preserve_string_identifiers(self):
        dataframe = pd.DataFrame({
            "event_id": pd.Series(
                ["001", "002"],
                dtype="string"
            )
        })

        result = serialize_to_json_compatible(dataframe)

        self.assertEqual(result[0]["event_id"], "001")
        self.assertIs(type(result[0]["event_id"]), str)

    def test_serialize_nullable_integer_column(self):
        dataframe = pd.DataFrame({
            "score": pd.Series(
                [2, pd.NA],
                dtype="Int64"
            )
        })

        result = serialize_to_json_compatible(dataframe)

        self.assertEqual(
            result,
            [{"score": 2}, {"score": None}]
        )
        self.assertIs(type(result[0]["score"]), int)

    def test_serialize_nullable_string_column(self):
        dataframe = pd.DataFrame({
            "venue": pd.Series(
                ["Craven Cottage", pd.NA],
                dtype="string"
            )
        })

        result = serialize_to_json_compatible(dataframe)

        self.assertEqual(
            result,
            [
                {"venue": "Craven Cottage"},
                {"venue": None}
            ]
        )

    def test_serialize_nullable_boolean_column(self):
        dataframe = pd.DataFrame({
            "active": pd.Series(
                [True, False, pd.NA],
                dtype="boolean"
            )
        })

        result = serialize_to_json_compatible(dataframe)

        self.assertIs(result[0]["active"], True)
        self.assertIs(result[1]["active"], False)
        self.assertIsNone(result[2]["active"])

    def test_serialize_dataframe_timestamp_column(self):
        dataframe = pd.DataFrame({
            "commence_time": pd.to_datetime(
                ["2026-12-12T15:00:00Z", None],
                utc=True
            )
        })

        result = serialize_to_json_compatible(dataframe)

        self.assertEqual(
            result,
            [
                {
                    "commence_time":
                        "2026-12-12T15:00:00+00:00"
                },
                {"commence_time": None}
            ]
        )

    def test_serialize_dataframe_missing_float(self):
        dataframe = pd.DataFrame({
            "price": [1.85, np.nan]
        })

        result = serialize_to_json_compatible(dataframe)

        self.assertEqual(
            result,
            [{"price": 1.85}, {"price": None}]
        )

    def test_reject_duplicate_dataframe_columns(self):
        dataframe = pd.DataFrame(
            [[1, 2]],
            columns=["price", "price"]
        )

        with self.assertRaises(ValueError):
            serialize_to_json_compatible(dataframe)

    def test_reject_non_string_dataframe_columns(self):
        dataframe = pd.DataFrame(
            [[1, 2]],
            columns=[0, 1]
        )

        with self.assertRaises(TypeError):
            serialize_to_json_compatible(dataframe)

    # ---------------------------------------------------------
    # Invalid input types
    # ---------------------------------------------------------

    def test_reject_non_string_dictionary_key(self):
        with self.assertRaises(TypeError):
            serialize_to_json_compatible({123: "value"})

    def test_reject_unsupported_object(self):
        with self.assertRaises(TypeError):
            serialize_to_json_compatible(object())

    def test_reject_set(self):
        with self.assertRaises(TypeError):
            serialize_to_json_compatible({1, 2, 3})

    def test_reject_numpy_array(self):
        with self.assertRaises(TypeError):
            serialize_to_json_compatible(
                np.array([1, 2, 3])
            )

    # ---------------------------------------------------------
    # Input immutability
    # ---------------------------------------------------------

    def test_dictionary_input_remains_unchanged(self):
        data = {
            "events": [
                {
                    "event_id": "001",
                    "price": np.float64(1.85)
                }
            ]
        }

        original = copy.deepcopy(data)

        result = serialize_to_json_compatible(data)

        self.assertEqual(data, original)

        self.assertIsNot(result, data)
        self.assertIsNot(
            result["events"],
            data["events"]
        )

        result["events"][0]["price"] = 2.50

        self.assertEqual(data, original)
        self.assertIs(
            type(data["events"][0]["price"]),
            np.float64
        )

    def test_dataframe_input_remains_unchanged(self):
        dataframe = pd.DataFrame({
            "event_id": pd.Series(
                ["001", "002"],
                dtype="string"
            ),
            "price": [1.85, np.nan],
            "score": pd.Series(
                [2, pd.NA],
                dtype="Int64"
            )
        })

        original = dataframe.copy(deep=True)

        result = serialize_to_json_compatible(dataframe)

        pd.testing.assert_frame_equal(
            dataframe,
            original
        )

        result[0]["price"] = 2.50

        pd.testing.assert_frame_equal(
            dataframe,
            original
        )

    # ---------------------------------------------------------
    # Strict JSON compliance
    # ---------------------------------------------------------

    def test_serialized_output_is_valid_strict_json(self):
        data = {
            "event_id": "001",
            "home_team": "Śląsk Wrocław",
            "price": np.float64(1.85),
            "score": pd.NA,
            "active": np.bool_(True),
            "timestamp": pd.Timestamp(
                "2026-12-12T15:00:00Z"
            ),
            "missing_price": np.nan
        }

        serialized = serialize_to_json_compatible(data)

        json_text = json.dumps(
            serialized,
            allow_nan=False,
            ensure_ascii=False
        )

        restored = json.loads(json_text)

        self.assertEqual(restored, serialized)
        self.assertEqual(restored["event_id"], "001")
        self.assertIsNone(restored["score"])
        self.assertIsNone(restored["missing_price"])
        self.assertIs(restored["active"], True)
        self.assertIn("Śląsk Wrocław", json_text)


if __name__ == "__main__":
    unittest.main()
