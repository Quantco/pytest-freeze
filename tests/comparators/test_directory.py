# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from __future__ import annotations

import re
from pathlib import Path

import pytest
from upath import UPath

from pytest_freeze.comparators.directory import DirectoryComparator


@pytest.fixture
def source_dir(tmp_upath: UPath) -> UPath:
    """Create a source directory for testing."""
    src = tmp_upath / "source"
    src.mkdir()
    return src


@pytest.fixture
def frozen_dir(tmp_upath: UPath) -> UPath:
    """Create a frozen directory path for testing."""
    return tmp_upath / "frozen"


# ----------------------------------- Load/Freeze Validation ----------------------------------


def test_load_asset_returns_path(tmp_path: Path) -> None:
    # Arrange
    path = UPath(tmp_path / "asset")

    # Act
    result = DirectoryComparator._load_asset(path)

    # Assert
    assert result == path


def test_freeze_nonexistent_source_raises(frozen_dir: UPath, tmp_path: Path) -> None:
    # Arrange
    nonexistent = tmp_path / "nonexistent"
    comparator = DirectoryComparator()

    # Act & Assert
    with pytest.raises(
        FileNotFoundError, match="Source directory to freeze does not exist"
    ):
        comparator.freeze_asset(nonexistent, frozen_dir)


def test_freeze_file_instead_of_directory_raises(
    frozen_dir: UPath, tmp_path: Path
) -> None:
    # Arrange
    file_path = tmp_path / "file.txt"
    file_path.write_text("content")
    comparator = DirectoryComparator()

    # Act & Assert
    with pytest.raises(
        NotADirectoryError, match="Source path to freeze is not a directory"
    ):
        comparator.freeze_asset(file_path, frozen_dir)


# ------------------------------------ Equal Directories -------------------------------------


def test_empty_directories(source_dir: UPath, frozen_dir: UPath) -> None:
    # Arrange
    comparator = DirectoryComparator()

    # Act
    comparator.freeze_asset(source_dir, frozen_dir)

    # Assert
    comparator.assert_asset_equal(source_dir, frozen_dir)


def test_nested_directories(source_dir: UPath, frozen_dir: UPath) -> None:
    # Arrange
    (source_dir / "subdir").mkdir()
    (source_dir / "subdir" / "nested.txt").write_text("nested content")
    (source_dir / "subdir" / "deep").mkdir()
    (source_dir / "subdir" / "deep" / "file.txt").write_text("deep content")
    comparator = DirectoryComparator()

    # Act
    comparator.freeze_asset(source_dir, frozen_dir)

    # Assert
    comparator.assert_asset_equal(source_dir, frozen_dir)


# ---------------------------------- Unexpected Differences ----------------------------------


def test_unexpected_added_file(source_dir: UPath, frozen_dir: UPath) -> None:
    # Arrange
    (source_dir / "original.txt").write_text("original")
    comparator = DirectoryComparator()
    comparator.freeze_asset(source_dir, frozen_dir)
    (source_dir / "new_file.txt").write_text("new content")

    # Act & Assert
    with pytest.raises(AssertionError, match="Unexpected files in generated"):
        comparator.assert_asset_equal(source_dir, frozen_dir)


def test_unexpected_missing_file(source_dir: UPath, frozen_dir: UPath) -> None:
    # Arrange
    (source_dir / "file1.txt").write_text("content1")
    (source_dir / "file2.txt").write_text("content2")
    comparator = DirectoryComparator()
    comparator.freeze_asset(source_dir, frozen_dir)
    (source_dir / "file2.txt").unlink()

    # Act & Assert
    with pytest.raises(AssertionError, match="Missing files in generated"):
        comparator.assert_asset_equal(source_dir, frozen_dir)


def test_different_content(source_dir: UPath, frozen_dir: UPath) -> None:
    # Arrange
    (source_dir / "file.txt").write_text("original content")
    comparator = DirectoryComparator()
    comparator.freeze_asset(source_dir, frozen_dir)
    (source_dir / "file.txt").write_text("modified content")

    # Act & Assert
    with pytest.raises(AssertionError, match="Files with different content"):
        comparator.assert_asset_equal(source_dir, frozen_dir)


# ----------------------------------- Expected Added Files -----------------------------------


def test_expected_added_file_not_flagged(source_dir: UPath, frozen_dir: UPath) -> None:
    # Arrange
    (source_dir / "original.txt").write_text("original")
    comparator = DirectoryComparator(expected_added_files={"new_file.txt"})
    comparator.freeze_asset(source_dir, frozen_dir)
    (source_dir / "new_file.txt").write_text("new content")

    # Act & Assert
    comparator.assert_asset_equal(source_dir, frozen_dir)


def test_expected_added_file_with_glob_pattern(
    source_dir: UPath, frozen_dir: UPath
) -> None:
    # Arrange
    (source_dir / "original.txt").write_text("original")
    comparator = DirectoryComparator(expected_added_files={"*.log"})
    comparator.freeze_asset(source_dir, frozen_dir)
    (source_dir / "app.log").write_text("log content")
    (source_dir / "error.log").write_text("error content")

    # Act & Assert
    comparator.assert_asset_equal(source_dir, frozen_dir)


def test_unexpected_added_file_still_flagged(
    source_dir: UPath, frozen_dir: UPath
) -> None:
    # Arrange
    (source_dir / "original.txt").write_text("original")
    comparator = DirectoryComparator(expected_added_files={"*.log"})
    comparator.freeze_asset(source_dir, frozen_dir)
    (source_dir / "unexpected.txt").write_text("unexpected")

    # Act & Assert
    with pytest.raises(AssertionError, match="Unexpected files in generated"):
        comparator.assert_asset_equal(source_dir, frozen_dir)


def test_expected_added_file_with_subdir_pattern(
    source_dir: UPath, frozen_dir: UPath
) -> None:
    # Arrange
    (source_dir / "original.txt").write_text("original")
    comparator = DirectoryComparator(expected_added_files={"logs/*.log"})
    comparator.freeze_asset(source_dir, frozen_dir)
    (source_dir / "logs").mkdir()
    (source_dir / "logs" / "app.log").write_text("log content")

    # Act & Assert
    comparator.assert_asset_equal(source_dir, frozen_dir)


# ---------------------------------- Expected Missing Files ----------------------------------


def test_expected_missing_file_not_flagged(
    source_dir: UPath, frozen_dir: UPath
) -> None:
    # Arrange
    (source_dir / "required.txt").write_text("required")
    (source_dir / "optional.txt").write_text("optional")
    comparator = DirectoryComparator(expected_missing_files={"optional.txt"})
    comparator.freeze_asset(source_dir, frozen_dir)
    (source_dir / "optional.txt").unlink()

    # Act & Assert
    comparator.assert_asset_equal(source_dir, frozen_dir)


def test_expected_missing_file_with_glob_pattern(
    source_dir: UPath, frozen_dir: UPath
) -> None:
    # Arrange
    (source_dir / "required.txt").write_text("required")
    (source_dir / "cache1.tmp").write_text("cache1")
    (source_dir / "cache2.tmp").write_text("cache2")
    comparator = DirectoryComparator(expected_missing_files={"*.tmp"})
    comparator.freeze_asset(source_dir, frozen_dir)
    (source_dir / "cache1.tmp").unlink()
    (source_dir / "cache2.tmp").unlink()

    # Act & Assert
    comparator.assert_asset_equal(source_dir, frozen_dir)


def test_unexpected_missing_file_still_flagged(
    source_dir: UPath, frozen_dir: UPath
) -> None:
    # Arrange
    (source_dir / "required.txt").write_text("required")
    (source_dir / "optional.tmp").write_text("optional")
    comparator = DirectoryComparator(expected_missing_files={"*.tmp"})
    comparator.freeze_asset(source_dir, frozen_dir)
    (source_dir / "required.txt").unlink()

    # Act & Assert
    with pytest.raises(AssertionError, match="Missing files in generated"):
        comparator.assert_asset_equal(source_dir, frozen_dir)


def test_expected_missing_file_with_subdir_pattern(
    source_dir: UPath, frozen_dir: UPath
) -> None:
    # Arrange
    (source_dir / "required.txt").write_text("required")
    (source_dir / "cache").mkdir()
    (source_dir / "cache" / "data.tmp").write_text("cache")
    comparator = DirectoryComparator(expected_missing_files={"cache/*.tmp"})
    comparator.freeze_asset(source_dir, frozen_dir)
    (source_dir / "cache" / "data.tmp").unlink()
    (source_dir / "cache").rmdir()

    # Act & Assert
    comparator.assert_asset_equal(source_dir, frozen_dir)


# ----------------------------------------- Replacers ----------------------------------------


def test_replacer_applied_during_comparison(
    source_dir: UPath, frozen_dir: UPath
) -> None:
    # Arrange
    (source_dir / "file.txt").write_text("timestamp: 2024-01-01")
    comparator = DirectoryComparator(
        replacers={"*.txt": lambda s: re.sub(r"\d{4}-\d{2}-\d{2}", "DATE", s)}
    )
    comparator.freeze_asset(source_dir, frozen_dir)
    (source_dir / "file.txt").write_text("timestamp: 2025-12-31")

    # Act & Assert
    comparator.assert_asset_equal(source_dir, frozen_dir)


def test_replacer_not_applied_during_freeze(
    source_dir: UPath, frozen_dir: UPath
) -> None:
    # Arrange
    (source_dir / "file.txt").write_text("uuid: abc-123-def")
    comparator = DirectoryComparator(
        replacers={"*.txt": lambda s: re.sub(r"uuid: [\w-]+", "uuid: REDACTED", s)}
    )

    # Act
    comparator.freeze_asset(source_dir, frozen_dir)

    # Assert
    frozen_content = (frozen_dir / "file.txt").read_text()
    assert frozen_content == "uuid: abc-123-def"


def test_replacer_with_glob_pattern(source_dir: UPath, frozen_dir: UPath) -> None:
    # Arrange
    (source_dir / "data.json").write_text('{"id": 12345}')
    (source_dir / "config.json").write_text('{"id": 67890}')
    (source_dir / "readme.txt").write_text("id: 11111")
    comparator = DirectoryComparator(
        replacers={"*.json": lambda s: re.sub(r'"id": \d+', '"id": 0', s)}
    )
    comparator.freeze_asset(source_dir, frozen_dir)
    (source_dir / "data.json").write_text('{"id": 99999}')
    (source_dir / "config.json").write_text('{"id": 88888}')

    # Act & Assert
    comparator.assert_asset_equal(source_dir, frozen_dir)
    (source_dir / "readme.txt").write_text("id: 22222")
    with pytest.raises(AssertionError, match="Files with different content"):
        comparator.assert_asset_equal(source_dir, frozen_dir)


def test_replacer_with_subdir_pattern(source_dir: UPath, frozen_dir: UPath) -> None:
    # Arrange
    (source_dir / "data").mkdir()
    (source_dir / "data" / "file.json").write_text('{"timestamp": "2024-01-01"}')
    (source_dir / "other.json").write_text('{"timestamp": "2024-01-01"}')
    comparator = DirectoryComparator(
        replacers={
            "data/*.json": lambda s: re.sub(
                r'"timestamp": "[^"]+"', '"timestamp": "DATE"', s
            )
        }
    )
    comparator.freeze_asset(source_dir, frozen_dir)
    (source_dir / "data" / "file.json").write_text('{"timestamp": "2025-12-31"}')

    # Act & Assert
    # Replacer applies to data/file.json - comparison should pass
    comparator.assert_asset_equal(source_dir, frozen_dir)

    # Replacer does NOT apply to other.json - comparison should fail
    (source_dir / "other.json").write_text('{"timestamp": "2025-12-31"}')
    with pytest.raises(AssertionError, match="Files with different content"):
        comparator.assert_asset_equal(source_dir, frozen_dir)


def test_multiple_replacers_applied_in_order(
    source_dir: UPath, frozen_dir: UPath
) -> None:
    # Arrange
    (source_dir / "file.txt").write_text("timestamp: 2024-01-01, uuid: abc-123")
    comparator = DirectoryComparator(
        replacers={
            "*.txt": lambda s: re.sub(r"\d{4}-\d{2}-\d{2}", "DATE", s),
            "file.*": lambda s: re.sub(r"uuid: [\w-]+", "uuid: REDACTED", s),
        }
    )
    comparator.freeze_asset(source_dir, frozen_dir)
    (source_dir / "file.txt").write_text("timestamp: 2025-12-31, uuid: xyz-789")

    # Act & Assert
    # Both replacers should be applied, so comparison should pass
    comparator.assert_asset_equal(source_dir, frozen_dir)


# -------------------------------------- Multiple Errors -------------------------------------


def test_multiple_error_types(source_dir: UPath, frozen_dir: UPath) -> None:
    # Arrange
    (source_dir / "keep.txt").write_text("keep")
    (source_dir / "modify.txt").write_text("original")
    (source_dir / "remove.txt").write_text("remove")
    comparator = DirectoryComparator()
    comparator.freeze_asset(source_dir, frozen_dir)
    (source_dir / "added.txt").write_text("added")
    (source_dir / "remove.txt").unlink()
    (source_dir / "modify.txt").write_text("modified")

    # Act
    with pytest.raises(AssertionError) as exc_info:
        comparator.assert_asset_equal(source_dir, frozen_dir)

    # Assert
    error_message = str(exc_info.value)
    assert "Unexpected files in generated" in error_message
    assert "Missing files in generated" in error_message
    assert "Files with different content" in error_message


# ------------------------------------- Freeze Overwrite -------------------------------------


def test_freeze_overwrites_existing(source_dir: UPath, frozen_dir: UPath) -> None:
    # Arrange
    (source_dir / "file.txt").write_text("version1")
    comparator = DirectoryComparator()
    comparator.freeze_asset(source_dir, frozen_dir)
    (source_dir / "file.txt").write_text("version2")

    # Act
    comparator.freeze_asset(source_dir, frozen_dir)

    # Assert
    assert (frozen_dir / "file.txt").read_text() == "version2"


def test_freeze_removes_old_files(source_dir: UPath, frozen_dir: UPath) -> None:
    # Arrange
    (source_dir / "old_file.txt").write_text("old")
    comparator = DirectoryComparator()
    comparator.freeze_asset(source_dir, frozen_dir)
    (source_dir / "old_file.txt").unlink()
    (source_dir / "new_file.txt").write_text("new")

    # Act
    comparator.freeze_asset(source_dir, frozen_dir)

    # Assert
    assert not (frozen_dir / "old_file.txt").exists()
    assert (frozen_dir / "new_file.txt").exists()


# --------------------------------------- Binary Files ---------------------------------------


def test_binary_file_equal(source_dir: UPath, frozen_dir: UPath) -> None:
    # Arrange
    (source_dir / "binary.bin").write_bytes(b"\x00\x01\x02\xff\xfe")
    comparator = DirectoryComparator()
    comparator.freeze_asset(source_dir, frozen_dir)

    # Act & Assert
    comparator.assert_asset_equal(source_dir, frozen_dir)


def test_binary_file_different(source_dir: UPath, frozen_dir: UPath) -> None:
    # Arrange
    (source_dir / "image.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00")
    comparator = DirectoryComparator()
    comparator.freeze_asset(source_dir, frozen_dir)
    (source_dir / "image.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x01")

    # Act & Assert
    with pytest.raises(AssertionError, match="Files with different content"):
        comparator.assert_asset_equal(source_dir, frozen_dir)


def test_binary_file_excluded_when_only_in_one_dir(
    source_dir: UPath, frozen_dir: UPath
) -> None:
    # Arrange - freeze with text file only
    (source_dir / "data.txt").write_text("text content")
    comparator = DirectoryComparator(expected_added_files={"*.png"})
    comparator.freeze_asset(source_dir, frozen_dir)
    # Add binary file after freezing
    (source_dir / "image.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00")

    # Act & Assert
    # Binary file is only in generated (not in frozen), excluded via pattern
    comparator.assert_asset_equal(source_dir, frozen_dir)


# -------------------------------------- S3 Directories --------------------------------------


def test_s3_to_s3_directory_comparison(s3_tmp_path: UPath) -> None:
    """Test that DirectoryComparator works when comparing S3 directory to S3
    directory."""
    # Arrange
    s3_source_dir = s3_tmp_path / "source"
    s3_frozen_dir = s3_tmp_path / "frozen"
    (s3_source_dir / "file1.txt").write_text("content1")
    (s3_source_dir / "file2.txt").write_text("content2")
    (s3_source_dir / "subdir").mkdir(parents=True, exist_ok=True)
    (s3_source_dir / "subdir" / "nested.txt").write_text("nested content")
    comparator = DirectoryComparator()

    # Act
    comparator.freeze_asset(s3_source_dir, s3_frozen_dir)

    # Assert
    assert (s3_frozen_dir / "file1.txt").exists()
    assert (s3_frozen_dir / "file2.txt").exists()
    assert (s3_frozen_dir / "subdir" / "nested.txt").exists()
    comparator.assert_asset_equal(s3_source_dir, s3_frozen_dir)


def test_s3_to_s3_with_replacers(s3_tmp_path: UPath) -> None:
    """Test that replacers work correctly with S3 directories."""
    # Arrange
    s3_source_dir = s3_tmp_path / "source"
    s3_frozen_dir = s3_tmp_path / "frozen"
    (s3_source_dir / "data.txt").write_text("timestamp: 2024-01-01")
    comparator = DirectoryComparator(
        replacers={"*.txt": lambda s: re.sub(r"\d{4}-\d{2}-\d{2}", "DATE", s)}
    )

    # Act
    comparator.freeze_asset(s3_source_dir, s3_frozen_dir)

    # Assert - frozen content has no replacers applied
    assert (s3_frozen_dir / "data.txt").read_text() == "timestamp: 2024-01-01"
    # But comparison succeeds because replacers are applied to both sides
    (s3_source_dir / "data.txt").write_text("timestamp: 2025-12-31")
    comparator.assert_asset_equal(s3_source_dir, s3_frozen_dir)


def test_s3_to_s3_detects_differences(s3_tmp_path: UPath) -> None:
    """Test that DirectoryComparator detects differences between S3 directories."""
    # Arrange
    s3_source_dir = s3_tmp_path / "source"
    s3_frozen_dir = s3_tmp_path / "frozen"
    (s3_source_dir / "file.txt").write_text("original")
    comparator = DirectoryComparator()
    comparator.freeze_asset(s3_source_dir, s3_frozen_dir)
    (s3_source_dir / "file.txt").write_text("modified")

    # Act & Assert
    with pytest.raises(AssertionError, match="Files with different content"):
        comparator.assert_asset_equal(s3_source_dir, s3_frozen_dir)


# --------------------------------- Path (not UPath) Support ----------------------------------


def test_path_freeze_and_compare(tmp_path: Path) -> None:
    """Test that DirectoryComparator works with pathlib.Path inputs."""
    # Arrange - use Path, not UPath
    source_dir = tmp_path / "source"
    source_dir.mkdir()
    frozen_dir = tmp_path / "frozen"
    (source_dir / "file.txt").write_text("content")
    (source_dir / "subdir").mkdir()
    (source_dir / "subdir" / "nested.txt").write_text("nested")
    comparator = DirectoryComparator()

    # Act - pass Path to freeze_asset
    comparator.freeze_asset(source_dir, UPath(frozen_dir))

    # Assert - pass Path to assert_asset_equal
    comparator.assert_asset_equal(source_dir, UPath(frozen_dir))


def test_path_detects_differences(tmp_path: Path) -> None:
    """Test that DirectoryComparator detects differences when using Path."""
    # Arrange
    source_dir = tmp_path / "source"
    source_dir.mkdir()
    frozen_dir = tmp_path / "frozen"
    (source_dir / "file.txt").write_text("original")
    comparator = DirectoryComparator()
    comparator.freeze_asset(source_dir, UPath(frozen_dir))
    (source_dir / "file.txt").write_text("modified")

    # Act & Assert
    with pytest.raises(AssertionError, match="Files with different content"):
        comparator.assert_asset_equal(source_dir, UPath(frozen_dir))


def test_path_with_replacers(tmp_path: Path) -> None:
    """Test that replacers work correctly with Path inputs."""
    # Arrange
    source_dir = tmp_path / "source"
    source_dir.mkdir()
    frozen_dir = tmp_path / "frozen"
    (source_dir / "data.txt").write_text("timestamp: 2024-01-01")
    comparator = DirectoryComparator(
        replacers={"*.txt": lambda s: re.sub(r"\d{4}-\d{2}-\d{2}", "DATE", s)}
    )

    # Act
    comparator.freeze_asset(source_dir, UPath(frozen_dir))
    (source_dir / "data.txt").write_text("timestamp: 2025-12-31")

    # Assert - comparison passes because replacers are applied
    comparator.assert_asset_equal(source_dir, UPath(frozen_dir))


def test_path_with_expected_files(tmp_path: Path) -> None:
    """Test that expected_added_files and expected_missing_files work with Path."""
    # Arrange
    source_dir = tmp_path / "source"
    source_dir.mkdir()
    frozen_dir = tmp_path / "frozen"
    (source_dir / "required.txt").write_text("required")
    (source_dir / "optional.txt").write_text("optional")
    comparator = DirectoryComparator(
        expected_missing_files={"optional.txt"},
        expected_added_files={"new.txt"},
    )
    comparator.freeze_asset(source_dir, UPath(frozen_dir))
    (source_dir / "optional.txt").unlink()
    (source_dir / "new.txt").write_text("new")

    # Act & Assert - no errors because both are expected
    comparator.assert_asset_equal(source_dir, UPath(frozen_dir))
