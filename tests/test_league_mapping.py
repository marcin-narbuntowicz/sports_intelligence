
"""Unit tests for cross-provider league mapping."""

import unittest

from config.league_mapping import (
    SPORTSDB_TO_ODDS_LEAGUE_MAPPING,
    get_odds_sport_key
)


class TestLeagueMapping(unittest.TestCase):
    """Test SportsDB to Odds API league mapping."""

    def test_premier_league_mapping(self):
        self.assertEqual(
            get_odds_sport_key("4328"),
            "soccer_epl"
        )

    def test_all_supported_league_mappings(self):
        expected_mapping = {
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

        for league_id, expected_key in expected_mapping.items():
            with self.subTest(league_id=league_id):
                self.assertEqual(
                    get_odds_sport_key(league_id),
                    expected_key
                )

    def test_unknown_league_id(self):
        self.assertIsNone(
            get_odds_sport_key("9999")
        )

    def test_empty_league_id(self):
        self.assertIsNone(
            get_odds_sport_key("")
        )

    def test_whitespace_only_league_id(self):
        self.assertIsNone(
            get_odds_sport_key("   ")
        )

    def test_league_id_with_surrounding_whitespace(self):
        self.assertIsNone(
            get_odds_sport_key(" 4328 ")
        )

    def test_integer_league_id(self):
        with self.assertRaises(TypeError):
            get_odds_sport_key(4328)

    def test_none_league_id(self):
        with self.assertRaises(TypeError):
            get_odds_sport_key(None)

    def test_other_invalid_input_types(self):
        invalid_values = [
            4328.0,
            True,
            [],
            {},
            ("4328",)
        ]

        for value in invalid_values:
            with self.subTest(value=value):
                with self.assertRaises(TypeError):
                    get_odds_sport_key(value)

    def test_mapping_dictionary_size(self):
        self.assertEqual(
            len(SPORTSDB_TO_ODDS_LEAGUE_MAPPING),
            10
        )

    def test_unique_sport_keys(self):
        sport_keys = list(
            SPORTSDB_TO_ODDS_LEAGUE_MAPPING.values()
        )

        self.assertEqual(
            len(sport_keys),
            len(set(sport_keys))
        )

    def test_lookup_does_not_modify_mapping(self):
        original_mapping = (
            SPORTSDB_TO_ODDS_LEAGUE_MAPPING.copy()
        )

        get_odds_sport_key("4328")
        get_odds_sport_key("9999")

        self.assertEqual(
            SPORTSDB_TO_ODDS_LEAGUE_MAPPING,
            original_mapping
        )


if __name__ == "__main__":
    unittest.main()
