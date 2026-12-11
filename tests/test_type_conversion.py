
import unittest

import pandas as pd
from pandas.testing import assert_series_equal

from processing.type_conversion import convert_to_utc


class TestTypeConversion(unittest.TestCase):

    def test_utc_timestamp(self):
        values = pd.Series([
            "2026-12-12T15:00:00Z"
        ])

        result = convert_to_utc(values)

        self.assertEqual(
            result.iloc[0],
            pd.Timestamp("2026-12-12T15:00:00Z")
        )

    def test_positive_utc_offset(self):
        values = pd.Series([
            "2026-12-12T16:00:00+01:00",
            "2026-12-12T17:00:00+02:00"
        ])

        result = convert_to_utc(values)

        expected = pd.Timestamp(
            "2026-12-12T15:00:00Z"
        )

        self.assertEqual(result.iloc[0], expected)
        self.assertEqual(result.iloc[1], expected)

    def test_negative_utc_offset(self):
        values = pd.Series([
            "2026-12-12T10:00:00-05:00"
        ])

        result = convert_to_utc(values)

        self.assertEqual(
            result.iloc[0],
            pd.Timestamp("2026-12-12T15:00:00Z")
        )

    def test_timestamp_without_timezone(self):
        values = pd.Series([
            "2026-12-12T15:00:00"
        ])

        result = convert_to_utc(values)

        self.assertEqual(
            result.iloc[0],
            pd.Timestamp("2026-12-12T15:00:00Z")
        )

    def test_mixed_timestamp_formats(self):
        values = pd.Series([
            "2026-12-12T15:00:00Z",
            "2026-12-12T16:00:00+01:00",
            "2026-12-12T17:00:00+02:00",
            "2026-12-12T10:00:00-05:00",
            "2026-12-12T15:00:00"
        ])

        result = convert_to_utc(values)

        expected = pd.Series(
            [pd.Timestamp("2026-12-12T15:00:00Z")] * 5,
            dtype="datetime64[ns, UTC]"
        )

        assert_series_equal(result, expected)

    def test_fractional_seconds(self):
        values = pd.Series([
            "2026-12-12T15:00:00.123Z",
            "2026-12-12T15:00:00.123456Z",
            "2026-12-12T15:00:00.123456789Z"
        ])

        result = convert_to_utc(values)

        expected = pd.Series([
            pd.Timestamp("2026-12-12T15:00:00.123Z"),
            pd.Timestamp("2026-12-12T15:00:00.123456Z"),
            pd.Timestamp("2026-12-12T15:00:00.123456789Z")
        ], dtype="datetime64[ns, UTC]")

        assert_series_equal(result, expected)

    def test_missing_values(self):
        values = pd.Series([
            "2026-12-12T15:00:00Z",
            None,
            pd.NA,
            pd.NaT,
            float("nan")
        ], dtype="object")

        result = convert_to_utc(values)

        self.assertEqual(len(result), 5)
        self.assertEqual(result.isna().sum(), 4)

        self.assertEqual(
            result.iloc[0],
            pd.Timestamp("2026-12-12T15:00:00Z")
        )

    def test_empty_series(self):
        values = pd.Series([], dtype="string")

        result = convert_to_utc(values)

        self.assertTrue(result.empty)

        self.assertEqual(
            str(result.dtype),
            "datetime64[ns, UTC]"
        )

    def test_invalid_timestamps(self):
        invalid_values = [
            "invalid_timestamp",
            "2026-13-12T15:00:00Z",
            "2026-02-30T15:00:00Z",
            "2026-12-12T25:00:00Z",
            "12/12/2026 15:00:00"
        ]

        for value in invalid_values:
            with self.subTest(value=value):
                values = pd.Series([value])

                with self.assertRaises(ValueError):
                    convert_to_utc(values)

    def test_output_data_type(self):
        values = pd.Series([
            "2026-12-12T15:00:00Z"
        ])

        result = convert_to_utc(values)

        self.assertIsInstance(result, pd.Series)

        self.assertEqual(
            str(result.dtype),
            "datetime64[ns, UTC]"
        )

    def test_index_and_name_preservation(self):
        values = pd.Series(
            [
                "2026-12-12T15:00:00Z",
                "2026-12-13T16:00:00Z"
            ],
            index=[10, 25],
            name="commence_time"
        )

        result = convert_to_utc(values)

        self.assertTrue(result.index.equals(values.index))
        self.assertEqual(result.name, values.name)

    def test_input_immutability(self):
        values = pd.Series([
            "2026-12-12T15:00:00Z",
            "2026-12-12T16:00:00+01:00"
        ])

        original_values = values.copy(deep=True)

        convert_to_utc(values)

        assert_series_equal(values, original_values)

    def test_utc_date_boundary(self):
        values = pd.Series([
            "2026-12-12T00:30:00+02:00",
            "2026-12-12T23:30:00-02:00"
        ])

        result = convert_to_utc(values)

        expected = pd.Series([
            pd.Timestamp("2026-12-11T22:30:00Z"),
            pd.Timestamp("2026-12-13T01:30:00Z")
        ], dtype="datetime64[ns, UTC]")

        assert_series_equal(result, expected)

    def test_idempotent_conversion(self):
        values = pd.Series([
            "2026-12-12T16:00:00+01:00",
            None
        ])

        first_result = convert_to_utc(values)
        second_result = convert_to_utc(first_result)

        assert_series_equal(
            first_result,
            second_result
        )


if __name__ == "__main__":
    unittest.main()
