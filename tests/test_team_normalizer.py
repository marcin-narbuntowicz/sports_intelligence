
"""Unit tests for team name normalization."""

import unittest
from unittest.mock import patch

from processing.team_normalizer import normalize_team_name


class TestTeamNormalizer(unittest.TestCase):
    """Test canonical team name representation."""

    def test_standard_team_name(self):
        self.assertEqual(
            normalize_team_name("Fulham"),
            "fulham"
        )

    def test_uppercase_team_name(self):
        self.assertEqual(
            normalize_team_name("FULHAM"),
            "fulham"
        )

    def test_mixed_case_team_name(self):
        self.assertEqual(
            normalize_team_name("FuLhAm"),
            "fulham"
        )

    def test_leading_and_trailing_whitespace(self):
        self.assertEqual(
            normalize_team_name("  Fulham  "),
            "fulham"
        )

    def test_repeated_internal_whitespace(self):
        self.assertEqual(
            normalize_team_name("Real    Madrid"),
            "real madrid"
        )

    def test_tabs_and_newlines(self):
        self.assertEqual(
            normalize_team_name("\tReal\n\tMadrid "),
            "real madrid"
        )

    def test_unicode_full_width_characters(self):
        self.assertEqual(
            normalize_team_name("ＦＵＬＨＡＭ"),
            "fulham"
        )

    def test_unicode_composed_and_decomposed_characters(self):
        composed = "Bayern München"
        decomposed = "Bayern Mu\u0308nchen"

        self.assertEqual(
            normalize_team_name(composed),
            normalize_team_name(decomposed)
        )

    def test_unicode_case_folding(self):
        self.assertEqual(
            normalize_team_name("Straße"),
            "strasse"
        )

    def test_preserve_diacritics(self):
        self.assertEqual(
            normalize_team_name("Bayern München"),
            "bayern münchen"
        )

    def test_preserve_punctuation(self):
        self.assertEqual(
            normalize_team_name("Paris Saint-Germain"),
            "paris saint-germain"
        )

    def test_preserve_team_suffixes(self):
        distinct_names = [
            ("Manchester United", "Manchester United U21"),
            ("Manchester United", "Manchester United Women"),
            ("Manchester United", "Manchester City"),
            ("Barcelona", "Barcelona B"),
            ("Chelsea", "Chelsea FC")
        ]

        for first_name, second_name in distinct_names:
            with self.subTest(
                first_name=first_name,
                second_name=second_name
            ):
                self.assertNotEqual(
                    normalize_team_name(first_name),
                    normalize_team_name(second_name)
                )

    def test_empty_string(self):
        with self.assertRaises(ValueError):
            normalize_team_name("")

    def test_whitespace_only_string(self):
        with self.assertRaises(ValueError):
            normalize_team_name(" \t\n ")

    def test_none_input(self):
        with self.assertRaises(TypeError):
            normalize_team_name(None)

    def test_other_invalid_input_types(self):
        invalid_values = [
            123,
            1.5,
            True,
            [],
            {},
            ("Fulham",)
        ]

        for value in invalid_values:
            with self.subTest(value=value):
                with self.assertRaises(TypeError):
                    normalize_team_name(value)

    def test_custom_alias(self):
        aliases = {
            "man utd": "manchester united"
        }

        self.assertEqual(
            normalize_team_name("Man Utd", aliases),
            "manchester united"
        )

    def test_normalize_alias_input(self):
        aliases = {
            "man utd": "manchester united"
        }

        self.assertEqual(
            normalize_team_name(
                "  MAN   UTD  ",
                aliases
            ),
            "manchester united"
        )

    def test_normalize_alias_target(self):
        aliases = {
            "man utd": "  MANCHESTER   UNITED  "
        }

        self.assertEqual(
            normalize_team_name("Man Utd", aliases),
            "manchester united"
        )

    def test_unknown_alias(self):
        aliases = {
            "man utd": "manchester united"
        }

        self.assertEqual(
            normalize_team_name("Liverpool", aliases),
            "liverpool"
        )

    @patch(
        "processing.team_normalizer.TEAM_ALIASES",
        {"man utd": "manchester united"}
    )
    def test_default_alias_configuration(self):
        self.assertEqual(
            normalize_team_name("Man Utd"),
            "manchester united"
        )

    @patch(
        "processing.team_normalizer.TEAM_ALIASES",
        {"man utd": "manchester united"}
    )
    def test_explicit_empty_alias_dictionary(self):
        self.assertEqual(
            normalize_team_name("Man Utd", {}),
            "man utd"
        )

    def test_single_level_alias_resolution(self):
        aliases = {
            "team a": "team b",
            "team b": "team c"
        }

        self.assertEqual(
            normalize_team_name("Team A", aliases),
            "team b"
        )

    def test_invalid_alias_target(self):
        invalid_targets = [
            (None, TypeError),
            (123, TypeError),
            ("", ValueError),
            ("   ", ValueError)
        ]

        for target, expected_error in invalid_targets:
            with self.subTest(target=target):
                aliases = {
                    "man utd": target
                }

                with self.assertRaises(expected_error):
                    normalize_team_name("Man Utd", aliases)

    def test_input_string_preservation(self):
        original_name = "  MANCHESTER   UTD  "

        normalize_team_name(original_name)

        self.assertEqual(
            original_name,
            "  MANCHESTER   UTD  "
        )

    def test_alias_dictionary_preservation(self):
        aliases = {
            "man utd": "Manchester United"
        }

        original_aliases = aliases.copy()

        normalize_team_name("Man Utd", aliases)

        self.assertEqual(
            aliases,
            original_aliases
        )

    def test_normalization_idempotence(self):
        original_name = "  ＢＡＹＥＲＮ   München  "

        first_result = normalize_team_name(
            original_name,
            {}
        )

        second_result = normalize_team_name(
            first_result,
            {}
        )

        self.assertEqual(
            first_result,
            second_result
        )


if __name__ == "__main__":
    unittest.main()
