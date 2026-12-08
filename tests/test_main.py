
import unittest
import requests

from unittest.mock import Mock, patch

from main import collect_matches, save_matches


class TestMatchCollection(unittest.TestCase):

    def setUp(self):

        self.leagues = [
            {
                "idLeague": "4328",
                "strLeague": "English Premier League"
            },
            {
                "idLeague": "4331",
                "strLeague": "German Bundesliga"
            }
        ]

        self.collector = Mock()

    @patch("main.time.sleep")
    def test_successful_collection(self, mock_sleep):

        self.collector.get_matches.side_effect = [
            [{"idEvent": "1001"}],
            [{"idEvent": "1002"}]
        ]

        matches, failed_leagues = collect_matches(
            self.collector,
            self.leagues
        )

        self.assertEqual(len(matches), 2)
        self.assertEqual(len(failed_leagues), 0)

        self.assertEqual(
            matches,
            [
                {"idEvent": "1001"},
                {"idEvent": "1002"}
            ]
        )

    @patch("main.time.sleep")
    def test_partial_collection(self, mock_sleep):

        self.collector.get_matches.side_effect = [
            [{"idEvent": "1001"}],
            requests.exceptions.ConnectionError(
                "Simulated API failure"
            )
        ]

        matches, failed_leagues = collect_matches(
            self.collector,
            self.leagues
        )

        self.assertEqual(len(matches), 1)
        self.assertEqual(len(failed_leagues), 1)

        self.assertEqual(
            matches,
            [{"idEvent": "1001"}]
        )

        self.assertEqual(
            failed_leagues,
            ["German Bundesliga"]
        )

    @patch("main.save_json")
    def test_save_complete_matches(self, mock_save):

        # Arrange
        matches = [
            {"idEvent": "1001"},
            {"idEvent": "1002"}
        ]

        failed_leagues = []

        # Act
        save_matches(matches, failed_leagues)

        # Assert
        mock_save.assert_called_once_with(
            matches,
            "matches.json"
        )

    @patch("main.save_json")
    def test_save_partial_matches(self, mock_save):

        # Arrange
        matches = [
            {"idEvent": "1001"}
        ]

        failed_leagues = ["German Bundesliga"]

        # Act
        save_matches(matches, failed_leagues)

        # Assert
        mock_save.assert_called_once_with(
            matches,
            "matches_partial.json"
        )


if __name__ == "__main__":
    unittest.main()
