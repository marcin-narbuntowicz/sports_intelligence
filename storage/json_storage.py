"""Provide validated and atomic JSON file storage."""

import json
import os
import tempfile
from pathlib import Path

from config.settings import StorageConfig
from storage.json_serializer import serialize_to_json_compatible


def _validate_filename(filename: str) -> None:
    """Validate a JSON filename without directory components."""

    if not isinstance(filename, str):
        raise TypeError("Filename must be a string.")

    if not filename.strip():
        raise ValueError("Filename must not be empty.")

    if filename != filename.strip():
        raise ValueError(
            "Filename must not contain surrounding whitespace."
        )

    if "/" in filename or "\\" in filename:
        raise ValueError(
            "Filename must not contain directory separators."
        )

    if "\x00" in filename:
        raise ValueError(
            "Filename must not contain null characters."
        )

    if Path(filename).suffix != ".json":
        raise ValueError(
            "Filename must have a .json extension."
        )


def _resolve_file_path(
    filename: str,
    directory: str | Path | None
) -> Path:
    """Resolve and validate the destination file path."""

    _validate_filename(filename)

    if directory is None:
        directory = StorageConfig.DEFAULT_DIRECTORY

    directory_path = Path(directory).resolve()
    file_path = directory_path / filename

    if file_path.is_symlink():
        raise ValueError(
            "Destination must not be a symbolic link."
        )

    if file_path.resolve().parent != directory_path:
        raise ValueError(
            "Destination must remain inside the storage directory."
        )

    return file_path


def _write_json_atomically(
    data: object,
    file_path: Path
) -> None:
    """Write JSON to a temporary file before replacing the target."""

    temporary_path = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding=StorageConfig.JSON_ENCODING,
            dir=file_path.parent,
            prefix=f".{file_path.name}.",
            suffix=".tmp",
            delete=False
        ) as temporary_file:

            temporary_path = Path(temporary_file.name)

            json.dump(
                data,
                temporary_file,
                indent=StorageConfig.JSON_INDENT,
                ensure_ascii=False,
                allow_nan=False
            )

        os.replace(temporary_path, file_path)

    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def save_json(
    data: object,
    filename: str,
    *,
    directory: str | Path | None = None
) -> None:
    """Serialize and atomically save data to a JSON file.

    Args:
        data: Supported Python, Pandas or NumPy data.
        filename: JSON filename without directory components.
        directory: Optional destination directory. Defaults
            to the project data directory.

    Raises:
        TypeError: If an unsupported input type is encountered.
        ValueError: If the filename or data is invalid.
        OSError: If a filesystem operation fails.

    An existing destination file is preserved if serialization
    or temporary file writing fails.
    """

    file_path = _resolve_file_path(filename, directory)

    serialized_data = serialize_to_json_compatible(data)

    file_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    _write_json_atomically(
        serialized_data,
        file_path
    )

    print(f"Data saved to: {file_path}")
