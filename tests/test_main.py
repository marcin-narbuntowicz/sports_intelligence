import unittest

from unittest.mock import Mock, patch, call

from collectors.exceptions import CollectorNetworkError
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
            CollectorNetworkError(
                "SportsDB",
                "eventsnextleague.php",
                "Simulated API failure",
                attempt=1,
            ),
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

    @patch("main.time.sleep")
    def test_collection_continues_after_failure(
        self, mock_sleep
    ):
        # Arrange
        leagues = [
            {
                "idLeague": "4328",
                "strLeague": "English Premier League",
            },
            {
                "idLeague": "4331",
                "strLeague": "German Bundesliga",
            },
            {
                "idLeague": "4335",
                "strLeague": "Spanish La Liga",
            },
        ]

        self.collector.get_matches.side_effect = [
            [{"idEvent": "1001"}],
            CollectorNetworkError(
                "SportsDB",
                "eventsnextleague.php",
                "Simulated API failure",
                attempt=1,
            ),
            [{"idEvent": "1003"}],
        ]

        # Act
        matches, failed_leagues = collect_matches(
            self.collector,
            leagues,
        )

        # Assert collected matches
        self.assertEqual(
            matches,
            [
                {"idEvent": "1001"},
                {"idEvent": "1003"},
            ],
        )

        # Assert failed league
        self.assertEqual(
            failed_leagues,
            ["German Bundesliga"],
        )

        # Assert collection continued after failure
        self.assertEqual(
            self.collector.get_matches.call_args_list,
            [
                call("4328"),
                call("4331"),
                call("4335"),
            ],
        )

        self.assertEqual(
            self.collector.get_matches.call_count,
            3,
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
