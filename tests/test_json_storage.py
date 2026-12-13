
"""Unit tests for validated and atomic JSON storage."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

from config.settings import StorageConfig
from storage.json_storage import save_json


class TestJSONStorage(unittest.TestCase):

    def setUp(self):
        self.temp_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_directory.cleanup)

        self.directory = Path(
            self.temp_directory.name
        ).resolve()

        self.filename = "matches.json"
        self.file_path = self.directory / self.filename

        self.original_data = [
            {"event_id": "001", "home_team": "Fulham"}
        ]

        self.new_data = [
            {"event_id": "002", "home_team": "Arsenal"}
        ]

        print_patcher = patch("builtins.print")
        self.mock_print = print_patcher.start()
        self.addCleanup(print_patcher.stop)

    def _read_json(self, file_path=None):
        if file_path is None:
            file_path = self.file_path

        with file_path.open(
            "r", encoding="utf-8"
        ) as file:
            return json.load(file)

    def _save_original_data(self):
        save_json(
            self.original_data,
            self.filename,
            directory=self.directory
        )

    def _assert_no_temporary_files(self):
        temporary_files = list(
            self.directory.glob("*.tmp")
        )

        self.assertEqual(temporary_files, [])

    # ---------------------------------------------------------
    # Public interface and configuration
    # ---------------------------------------------------------

    def test_backward_compatible_interface(self):
        with patch.object(
            StorageConfig,
            "DEFAULT_DIRECTORY",
            self.directory
        ):
            result = save_json(
                self.original_data,
                self.filename
            )

        self.assertIsNone(result)
        self.assertEqual(
            self._read_json(),
            self.original_data
        )

    def test_default_directory_is_project_relative(self):
        project_root = Path(
            __file__
        ).resolve().parents[1]

        self.assertEqual(
            StorageConfig.DEFAULT_DIRECTORY,
            project_root / "data"
        )

    def test_default_directory_is_independent_of_cwd(self):
        original_cwd = Path.cwd()

        self.addCleanup(os.chdir, original_cwd)

        with patch.object(
            StorageConfig,
            "DEFAULT_DIRECTORY",
            self.directory
        ):
            with tempfile.TemporaryDirectory() as other:
                try:
                    os.chdir(other)

                    save_json(
                        self.original_data,
                        self.filename
                    )

                    self.assertFalse(
                        (Path(other) / self.filename).exists()
                    )

                finally:
                    os.chdir(original_cwd)

        self.assertEqual(
            self._read_json(),
            self.original_data
        )

    def test_custom_path_directory(self):
        save_json(
            self.original_data,
            self.filename,
            directory=self.directory
        )

        self.assertTrue(self.file_path.is_file())

    def test_custom_string_directory(self):
        save_json(
            self.original_data,
            self.filename,
            directory=str(self.directory)
        )

        self.assertTrue(self.file_path.is_file())

    def test_create_missing_directories(self):
        directory = (
            self.directory / "normalized" / "football"
        )

        save_json(
            self.original_data,
            self.filename,
            directory=directory
        )

        self.assertTrue(
            (directory / self.filename).is_file()
        )

    def test_directory_argument_is_keyword_only(self):
        with self.assertRaises(TypeError):
            save_json(
                self.original_data,
                self.filename,
                self.directory
            )

    # ---------------------------------------------------------
    # Filename and path validation
    # ---------------------------------------------------------

    def test_reject_non_string_filename(self):
        with self.assertRaises(TypeError):
            save_json(
                [],
                123,
                directory=self.directory
            )

    def test_reject_empty_filename(self):
        with self.assertRaises(ValueError):
            save_json(
                [],
                "",
                directory=self.directory
            )

    def test_reject_whitespace_filename(self):
        with self.assertRaises(ValueError):
            save_json(
                [],
                "   ",
                directory=self.directory
            )

    def test_reject_surrounding_whitespace(self):
        for filename in [
            " matches.json",
            "matches.json "
        ]:
            with self.subTest(filename=filename):
                with self.assertRaises(ValueError):
                    save_json(
                        [],
                        filename,
                        directory=self.directory
                    )

    def test_reject_parent_directory_traversal(self):
        with self.assertRaises(ValueError):
            save_json(
                [],
                "../matches.json",
                directory=self.directory
            )

    def test_reject_absolute_path(self):
        with self.assertRaises(ValueError):
            save_json(
                [],
                "/tmp/matches.json",
                directory=self.directory
            )

    def test_reject_nested_filename(self):
        with self.assertRaises(ValueError):
            save_json(
                [],
                "normalized/matches.json",
                directory=self.directory
            )

    def test_reject_windows_directory_separator(self):
        with self.assertRaises(ValueError):
            save_json(
                [],
                "normalized\\matches.json",
                directory=self.directory
            )

    def test_reject_null_character(self):
        with self.assertRaises(ValueError):
            save_json(
                [],
                "matches\x00.json",
                directory=self.directory
            )

    def test_reject_invalid_extension(self):
        for filename in [
            "matches.csv",
            "matches.txt",
            "matches",
            "matches.JSON",
            ".json"
        ]:
            with self.subTest(filename=filename):
                with self.assertRaises(ValueError):
                    save_json(
                        [],
                        filename,
                        directory=self.directory
                    )

    def test_reject_symbolic_link_destination(self):
        target = self.directory / "original.json"
        target.write_text(
            '{"original": true}',
            encoding="utf-8"
        )

        self.file_path.symlink_to(target)

        with self.assertRaises(ValueError):
            save_json(
                self.new_data,
                self.filename,
                directory=self.directory
            )

        self.assertEqual(
            self._read_json(target),
            {"original": True}
        )

        self.assertTrue(self.file_path.is_symlink())

    def test_reject_dangling_symbolic_link(self):
        target = self.directory / "missing.json"

        self.file_path.symlink_to(target)

        with self.assertRaises(ValueError):
            save_json(
                self.new_data,
                self.filename,
                directory=self.directory
            )

        self.assertFalse(target.exists())

    def test_invalid_filename_creates_no_files(self):
        with self.assertRaises(ValueError):
            save_json(
                [],
                "../invalid.json",
                directory=self.directory
            )

        self.assertEqual(
            list(self.directory.iterdir()),
            []
        )

    # ---------------------------------------------------------
    # JSON serialization and data integrity
    # ---------------------------------------------------------

    def test_save_raw_list(self):
        self._save_original_data()

        self.assertEqual(
            self._read_json(),
            self.original_data
        )

    def test_save_dictionary(self):
        data = {"events": 10, "success": True}

        save_json(
            data,
            self.filename,
            directory=self.directory
        )

        self.assertEqual(self._read_json(), data)

    def test_save_empty_list(self):
        save_json(
            [],
            self.filename,
            directory=self.directory
        )

        self.assertEqual(self._read_json(), [])

    def test_save_unicode_data(self):
        data = {"team": "Śląsk Wrocław – Málaga"}

        save_json(
            data,
            self.filename,
            directory=self.directory
        )

        self.assertEqual(self._read_json(), data)

        content = self.file_path.read_text(
            encoding="utf-8"
        )

        self.assertIn("Śląsk Wrocław", content)

    def test_save_dataframe(self):
        dataframe = pd.DataFrame({
            "event_id": ["001", "002"],
            "price": [1.85, 2.50]
        })

        save_json(
            dataframe,
            self.filename,
            directory=self.directory
        )

        self.assertEqual(
            self._read_json(),
            [
                {"event_id": "001", "price": 1.85},
                {"event_id": "002", "price": 2.50}
            ]
        )

    def test_save_dataframe_with_missing_values(self):
        dataframe = pd.DataFrame({
            "event_id": ["001", "002"],
            "price": [1.85, np.nan],
            "score": pd.Series(
                [2, pd.NA],
                dtype="Int64"
            )
        })

        save_json(
            dataframe,
            self.filename,
            directory=self.directory
        )

        self.assertEqual(
            self._read_json(),
            [
                {
                    "event_id": "001",
                    "price": 1.85,
                    "score": 2
                },
                {
                    "event_id": "002",
                    "price": None,
                    "score": None
                }
            ]
        )

    def test_save_empty_dataframe(self):
        dataframe = pd.DataFrame(
            columns=["event_id", "price"]
        )

        save_json(
            dataframe,
            self.filename,
            directory=self.directory
        )

        self.assertEqual(self._read_json(), [])

    def test_save_numpy_values(self):
        data = {
            "events": np.int64(10),
            "price": np.float64(1.85),
            "active": np.bool_(True)
        }

        save_json(
            data,
            self.filename,
            directory=self.directory
        )

        result = self._read_json()

        self.assertIs(type(result["events"]), int)
        self.assertIs(type(result["price"]), float)
        self.assertIs(result["active"], True)

    def test_save_utc_timestamp(self):
        data = {
            "timestamp": pd.Timestamp(
                "2026-12-12T15:00:00Z"
            )
        }

        save_json(
            data,
            self.filename,
            directory=self.directory
        )

        self.assertEqual(
            self._read_json()["timestamp"],
            "2026-12-12T15:00:00+00:00"
        )

    def test_json_output_uses_configured_indentation(self):
        data = {"events": 10}

        save_json(
            data,
            self.filename,
            directory=self.directory
        )

        expected = json.dumps(
            data,
            indent=StorageConfig.JSON_INDENT,
            ensure_ascii=False,
            allow_nan=False
        )

        self.assertEqual(
            self.file_path.read_text(encoding="utf-8"),
            expected
        )

    def test_dataframe_input_remains_unchanged(self):
        dataframe = pd.DataFrame({
            "event_id": ["001"],
            "price": [1.85]
        })

        original = dataframe.copy(deep=True)

        save_json(
            dataframe,
            self.filename,
            directory=self.directory
        )

        pd.testing.assert_frame_equal(
            dataframe,
            original
        )

    # ---------------------------------------------------------
    # Atomic writing
    # ---------------------------------------------------------

    def test_replace_existing_file(self):
        self._save_original_data()

        save_json(
            self.new_data,
            self.filename,
            directory=self.directory
        )

        self.assertEqual(
            self._read_json(),
            self.new_data
        )

        self._assert_no_temporary_files()

    def test_temporary_file_is_in_destination_directory(self):
        real_replace = os.replace

        def inspect_replace(source, destination):
            source = Path(source)
            destination = Path(destination)

            self.assertEqual(
                source.parent,
                destination.parent
            )

            self.assertNotEqual(source, destination)
            self.assertTrue(source.is_file())
            self.assertEqual(source.suffix, ".tmp")

            self.assertEqual(
                self._read_json(source),
                self.new_data
            )

            real_replace(source, destination)

        with patch(
            "storage.json_storage.os.replace",
            side_effect=inspect_replace
        ) as mock_replace:

            save_json(
                self.new_data,
                self.filename,
                directory=self.directory
            )

        mock_replace.assert_called_once()

        self.assertEqual(
            self._read_json(),
            self.new_data
        )

    def test_original_remains_until_atomic_replacement(self):
        self._save_original_data()

        real_replace = os.replace

        def inspect_replace(source, destination):
            self.assertEqual(
                self._read_json(),
                self.original_data
            )

            self.assertEqual(
                self._read_json(Path(source)),
                self.new_data
            )

            real_replace(source, destination)

        with patch(
            "storage.json_storage.os.replace",
            side_effect=inspect_replace
        ):
            save_json(
                self.new_data,
                self.filename,
                directory=self.directory
            )

        self.assertEqual(
            self._read_json(),
            self.new_data
        )

    def test_successful_write_leaves_no_temporary_files(self):
        self._save_original_data()

        self._assert_no_temporary_files()

        self.assertEqual(
            list(self.directory.iterdir()),
            [self.file_path]
        )

    # ---------------------------------------------------------
    # Fault injection and failure recovery
    # ---------------------------------------------------------

    def test_serialization_failure_preserves_original(self):
        self._save_original_data()

        original_bytes = self.file_path.read_bytes()

        with self.assertRaises(TypeError):
            save_json(
                {"unsupported": object()},
                self.filename,
                directory=self.directory
            )

        self.assertEqual(
            self.file_path.read_bytes(),
            original_bytes
        )

        self._assert_no_temporary_files()

    def test_infinite_value_preserves_original(self):
        self._save_original_data()

        original_bytes = self.file_path.read_bytes()

        with self.assertRaises(ValueError):
            save_json(
                {"price": float("inf")},
                self.filename,
                directory=self.directory
            )

        self.assertEqual(
            self.file_path.read_bytes(),
            original_bytes
        )

        self._assert_no_temporary_files()

    def test_serialization_failure_creates_no_directory(self):
        directory = self.directory / "new"

        with self.assertRaises(TypeError):
            save_json(
                object(),
                self.filename,
                directory=directory
            )

        self.assertFalse(directory.exists())

    def test_partial_write_failure_preserves_original(self):
        self._save_original_data()

        original_bytes = self.file_path.read_bytes()

        def failing_dump(data, file, **kwargs):
            file.write('{"incomplete":')
            raise OSError("Simulated write failure")

        with patch(
            "storage.json_storage.json.dump",
            side_effect=failing_dump
        ):
            with self.assertRaisesRegex(
                OSError,
                "Simulated write failure"
            ):
                save_json(
                    self.new_data,
                    self.filename,
                    directory=self.directory
                )

        self.assertEqual(
            self.file_path.read_bytes(),
            original_bytes
        )

        self._assert_no_temporary_files()

    def test_write_failure_without_existing_file(self):
        def failing_dump(data, file, **kwargs):
            file.write('{"incomplete":')
            raise OSError("Simulated write failure")

        with patch(
            "storage.json_storage.json.dump",
            side_effect=failing_dump
        ):
            with self.assertRaises(OSError):
                save_json(
                    self.new_data,
                    self.filename,
                    directory=self.directory
                )

        self.assertFalse(self.file_path.exists())
        self._assert_no_temporary_files()

    def test_replace_failure_preserves_original(self):
        self._save_original_data()

        original_bytes = self.file_path.read_bytes()

        with patch(
            "storage.json_storage.os.replace",
            side_effect=OSError(
                "Simulated replacement failure"
            )
        ):
            with self.assertRaisesRegex(
                OSError,
                "Simulated replacement failure"
            ):
                save_json(
                    self.new_data,
                    self.filename,
                    directory=self.directory
                )

        self.assertEqual(
            self.file_path.read_bytes(),
            original_bytes
        )

        self._assert_no_temporary_files()

    def test_temporary_file_creation_failure(self):
        self._save_original_data()

        original_bytes = self.file_path.read_bytes()

        with patch(
            "storage.json_storage.tempfile.NamedTemporaryFile",
            side_effect=OSError(
                "Simulated temporary file failure"
            )
        ):
            with self.assertRaises(OSError):
                save_json(
                    self.new_data,
                    self.filename,
                    directory=self.directory
                )

        self.assertEqual(
            self.file_path.read_bytes(),
            original_bytes
        )

        self._assert_no_temporary_files()

    def test_directory_creation_failure(self):
        with patch(
            "storage.json_storage.Path.mkdir",
            side_effect=PermissionError(
                "Simulated permission failure"
            )
        ):
            with self.assertRaises(PermissionError):
                save_json(
                    self.new_data,
                    self.filename,
                    directory=self.directory
                )

        self.assertFalse(self.file_path.exists())

    def test_success_message_after_completed_write(self):
        self._save_original_data()

        self.mock_print.assert_called_once_with(
            f"Data saved to: {self.file_path}"
        )

    def test_no_success_message_after_failed_write(self):
        with patch(
            "storage.json_storage.json.dump",
            side_effect=OSError("Write failure")
        ):
            with self.assertRaises(OSError):
                save_json(
                    self.new_data,
                    self.filename,
                    directory=self.directory
                )

        self.mock_print.assert_not_called()


if __name__ == "__main__":
    unittest.main()
