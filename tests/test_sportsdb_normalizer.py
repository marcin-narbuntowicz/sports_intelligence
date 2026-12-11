
import unittest
from copy import deepcopy

import pandas as pd
from pandas.testing import assert_frame_equal

from processing.sportsdb_normalizer import normalize_matches


class TestSportsDBNormalizer(unittest.TestCase):

    def setUp(self):
        self.raw_matches = [
            {
                "idEvent": "TEST_EVENT_001",
                "idLeague": "4328",
                "strLeague": "English Premier League",
                "strSport": "Soccer",
                "strSeason": "2026-2027",
                "strHomeTeam": "Team A",
                "strAwayTeam": "Team B",
                "idHomeTeam": "001001",
                "idAwayTeam": "001002",
                "strTimestamp": "2026-12-12T15:00:00",
                "intRound": "15",
                "intHomeScore": None,
                "intAwayScore": None,
                "strStatus": "NS",
                "strVenue": "Test Stadium",
                "strCountry": "England"
            }
        ]

        self.expected_columns = [
            "event_id",
            "league_id",
            "league_name",
            "sport",
            "season",
            "home_team",
            "away_team",
            "home_team_id",
            "away_team_id",
            "commence_time",
            "round",
            "home_score",
            "away_score",
            "status",
            "venue",
            "country"
        ]

        self.expected_dtypes = {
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

    def test_successful_normalization(self):
        result = normalize_matches(self.raw_matches)

        self.assertIsInstance(result, pd.DataFrame)
        self.assertEqual(result.shape, (1, 16))

    def test_normalized_record_values(self):
        result = normalize_matches(self.raw_matches)

        expected_record = {
            "event_id": "TEST_EVENT_001",
            "league_id": "4328",
            "league_name": "English Premier League",
            "sport": "Soccer",
            "season": "2026-2027",
            "home_team": "Team A",
            "away_team": "Team B",
            "home_team_id": "001001",
            "away_team_id": "001002",
            "commence_time": pd.Timestamp(
                "2026-12-12T15:00:00Z"
            ),
            "round": 15,
            "status": "NS",
            "venue": "Test Stadium",
            "country": "England"
        }

        for column, expected_value in expected_record.items():
            with self.subTest(column=column):
                self.assertEqual(
                    result.iloc[0][column],
                    expected_value
                )

        self.assertTrue(pd.isna(result.iloc[0]["home_score"]))
        self.assertTrue(pd.isna(result.iloc[0]["away_score"]))

    def test_column_order(self):
        result = normalize_matches(self.raw_matches)

        self.assertEqual(
            result.columns.tolist(),
            self.expected_columns
        )

    def test_data_types(self):
        result = normalize_matches(self.raw_matches)

        self.assertEqual(
            result.dtypes.astype(str).to_dict(),
            self.expected_dtypes
        )

    def test_empty_input(self):
        result = normalize_matches([])

        self.assertTrue(result.empty)
        self.assertEqual(result.shape, (0, 16))

        self.assertEqual(
            result.columns.tolist(),
            self.expected_columns
        )

        self.assertEqual(
            result.dtypes.astype(str).to_dict(),
            self.expected_dtypes
        )

    def test_multiple_events(self):
        second_event = deepcopy(self.raw_matches[0])

        second_event["idEvent"] = "TEST_EVENT_002"
        second_event["strHomeTeam"] = "Team C"
        second_event["strAwayTeam"] = "Team D"

        self.raw_matches.append(second_event)

        result = normalize_matches(self.raw_matches)

        self.assertEqual(result.shape, (2, 16))

        self.assertEqual(
            result["event_id"].tolist(),
            ["TEST_EVENT_001", "TEST_EVENT_002"]
        )

        self.assertEqual(
            result["home_team"].tolist(),
            ["Team A", "Team C"]
        )

    def test_additional_source_fields(self):
        self.raw_matches[0]["strDescriptionEN"] = (
            "Additional event description"
        )
        self.raw_matches[0]["strThumb"] = "example.jpg"

        result = normalize_matches(self.raw_matches)

        self.assertEqual(result.shape, (1, 16))
        self.assertNotIn("strDescriptionEN", result.columns)
        self.assertNotIn("strThumb", result.columns)

    def test_missing_scores(self):
        result = normalize_matches(self.raw_matches)

        self.assertIs(result.iloc[0]["home_score"], pd.NA)
        self.assertIs(result.iloc[0]["away_score"], pd.NA)

    def test_completed_match_scores(self):
        self.raw_matches[0]["intHomeScore"] = "3"
        self.raw_matches[0]["intAwayScore"] = "1"
        self.raw_matches[0]["strStatus"] = "FT"

        result = normalize_matches(self.raw_matches)

        self.assertEqual(result.iloc[0]["home_score"], 3)
        self.assertEqual(result.iloc[0]["away_score"], 1)
        self.assertEqual(result.iloc[0]["status"], "FT")

    def test_zero_scores(self):
        self.raw_matches[0]["intHomeScore"] = "0"
        self.raw_matches[0]["intAwayScore"] = "0"

        result = normalize_matches(self.raw_matches)

        self.assertEqual(result.iloc[0]["home_score"], 0)
        self.assertEqual(result.iloc[0]["away_score"], 0)

        self.assertFalse(
            pd.isna(result.iloc[0]["home_score"])
        )
        self.assertFalse(
            pd.isna(result.iloc[0]["away_score"])
        )

    def test_missing_round(self):
        self.raw_matches[0]["intRound"] = None

        result = normalize_matches(self.raw_matches)

        self.assertIs(result.iloc[0]["round"], pd.NA)

    def test_missing_timestamp(self):
        self.raw_matches[0]["strTimestamp"] = None

        result = normalize_matches(self.raw_matches)

        self.assertTrue(
            pd.isna(result.iloc[0]["commence_time"])
        )

    def test_invalid_input_type(self):
        invalid_inputs = [
            None,
            {},
            "invalid",
            123,
            1.5,
            True,
            ()
        ]

        for invalid_input in invalid_inputs:
            with self.subTest(value=invalid_input):
                with self.assertRaisesRegex(
                    TypeError,
                    "raw_matches must be a list"
                ):
                    normalize_matches(invalid_input)

    def test_missing_source_keys(self):
        required_fields = list(self.raw_matches[0].keys())

        for field in required_fields:
            with self.subTest(field=field):
                raw_matches = deepcopy(self.raw_matches)

                del raw_matches[0][field]

                with self.assertRaises(KeyError) as context:
                    normalize_matches(raw_matches)

                self.assertEqual(
                    context.exception.args[0],
                    field
                )

    def test_invalid_timestamp(self):
        self.raw_matches[0]["strTimestamp"] = (
            "invalid_timestamp"
        )

        with self.assertRaises(ValueError):
            normalize_matches(self.raw_matches)

    def test_invalid_round(self):
        self.raw_matches[0]["intRound"] = "invalid_round"

        with self.assertRaises(ValueError):
            normalize_matches(self.raw_matches)

    def test_invalid_scores(self):
        for field in ["intHomeScore", "intAwayScore"]:
            with self.subTest(field=field):
                raw_matches = deepcopy(self.raw_matches)

                raw_matches[0][field] = "invalid_score"

                with self.assertRaises(ValueError):
                    normalize_matches(raw_matches)

    def test_identifier_preservation(self):
        self.raw_matches[0]["idEvent"] = "000123"
        self.raw_matches[0]["idLeague"] = "004328"

        result = normalize_matches(self.raw_matches)

        self.assertEqual(
            result.iloc[0]["event_id"],
            "000123"
        )

        self.assertEqual(
            result.iloc[0]["league_id"],
            "004328"
        )

        self.assertEqual(
            result.iloc[0]["home_team_id"],
            "001001"
        )

        self.assertEqual(
            result.iloc[0]["away_team_id"],
            "001002"
        )

    def test_duplicate_preservation(self):
        self.raw_matches.append(
            deepcopy(self.raw_matches[0])
        )

        result = normalize_matches(self.raw_matches)

        self.assertEqual(result.shape, (2, 16))
        self.assertEqual(result.duplicated().sum(), 1)

    def test_input_immutability(self):
        original_data = deepcopy(self.raw_matches)

        normalize_matches(self.raw_matches)

        self.assertEqual(self.raw_matches, original_data)

    def test_deterministic_output(self):
        first_result = normalize_matches(self.raw_matches)
        second_result = normalize_matches(self.raw_matches)

        assert_frame_equal(first_result, second_result)

    def test_utc_timestamp_conversion(self):
        self.raw_matches[0]["strTimestamp"] = (
            "2026-12-12T16:00:00+01:00"
        )

        result = normalize_matches(self.raw_matches)

        self.assertEqual(
            result.iloc[0]["commence_time"],
            pd.Timestamp("2026-12-12T15:00:00Z")
        )

    def test_local_timestamp_inconsistency(self):
        self.raw_matches[0]["dateEventLocal"] = "2026-10-10"
        self.raw_matches[0]["strTimeLocal"] = ""

        result = normalize_matches(self.raw_matches)

        self.assertEqual(
            result.iloc[0]["commence_time"],
            pd.Timestamp("2026-12-12T15:00:00Z")
        )

        self.assertNotIn("dateEventLocal", result.columns)
        self.assertNotIn("strTimeLocal", result.columns)

    def test_missing_metadata_values(self):
        self.raw_matches[0]["strVenue"] = None
        self.raw_matches[0]["strCountry"] = None

        result = normalize_matches(self.raw_matches)

        self.assertIs(result.iloc[0]["venue"], pd.NA)
        self.assertIs(result.iloc[0]["country"], pd.NA)


    def test_mixed_timestamp_formats(self):
        second_event = deepcopy(self.raw_matches[0])
        third_event = deepcopy(self.raw_matches[0])

        second_event["idEvent"] = "TEST_EVENT_002"
        third_event["idEvent"] = "TEST_EVENT_003"

        second_event["strTimestamp"] = (
            "2026-12-12T16:00:00+01:00"
        )
        third_event["strTimestamp"] = (
            "2026-12-12T15:00:00Z"
        )

        self.raw_matches.extend([
            second_event,
            third_event
        ])

        result = normalize_matches(self.raw_matches)

        expected = pd.Timestamp(
            "2026-12-12T15:00:00Z"
        )

        self.assertEqual(result.shape, (3, 16))

        self.assertEqual(
            result["commence_time"].tolist(),
            [expected, expected, expected]
        )

        self.assertEqual(
            str(result["commence_time"].dtype),
            "datetime64[ns, UTC]"
        )


if __name__ == "__main__":
    unittest.main()
