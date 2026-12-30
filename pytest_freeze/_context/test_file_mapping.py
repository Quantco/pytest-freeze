# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from __future__ import annotations

from pathlib import Path

_TEST_FILE_PATHS: dict[str, Path] = {}


def set_test_file_paths(mapping: dict[str, Path]) -> None:
    """Set the mapping from test IDs to test file paths.

    This is populated during test collection and used by TestLocalAssetStorage to
    resolve test IDs to their corresponding test file directories.
    """
    global _TEST_FILE_PATHS
    _TEST_FILE_PATHS = mapping


def get_test_file_path(test_id: str) -> Path | None:
    """Get the test file path for a given test ID from the collection mapping.

    Args:
        test_id: The test ID to look up.

    Returns:
        The path to the test file, or None if not in the mapping.
    """
    return _TEST_FILE_PATHS.get(test_id)


def clear_test_file_paths() -> None:
    """Clear the test file paths mapping."""
    global _TEST_FILE_PATHS
    _TEST_FILE_PATHS = {}
