# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from collections.abc import Callable
from pathlib import Path

import pytest

from pytest_freeze._context.asset_storage import (
    CentralAssetStorage,
    TestLocalAssetStorage,
    stem_test_id,
    validate_subdir,
)
from pytest_freeze._context.in_repo import InRepoFreezeContext
from pytest_freeze._context.local import LocalFreezeContext
from pytest_freeze._context.s3 import S3FreezeContext


def _create_test_local_storage(
    scan_root: Path,
    *extra_scan_roots: Path,
    map_test_id_fn: Callable[[str], str] | None = None,
) -> TestLocalAssetStorage:
    """Create a storage that scans the given roots; `scan_root` is also the rootdir."""
    storage = TestLocalAssetStorage(map_test_id_fn=map_test_id_fn)
    storage._rootpath = scan_root
    storage._testpaths = (scan_root, *extra_scan_roots)
    return storage


# ------------------------------------------------------------------------------
# CentralAssetStorage
# ------------------------------------------------------------------------------


def test_central_asset_dir_returns_configured_path(tmp_path: Path) -> None:
    storage = CentralAssetStorage(path=tmp_path)
    assert storage.asset_dir("any_test_id", InRepoFreezeContext) == tmp_path
    assert storage.asset_dir("any_test_id", S3FreezeContext) == tmp_path
    assert storage.asset_dir("any_test_id", LocalFreezeContext) == tmp_path


# ------------------------------------------------------------------------------
# TestLocalAssetStorage
# ------------------------------------------------------------------------------


def test_validate_subdir_accepts_single_name() -> None:
    validate_subdir("_expectation")


@pytest.mark.parametrize("subdir", ["_expectation/local", "a\\b", "", ".", ".."])
def test_validate_subdir_rejects_invalid_values(subdir: str) -> None:
    with pytest.raises(ValueError, match="single directory name"):
        validate_subdir(subdir)


def test_test_local_rejects_nested_subdir() -> None:
    with pytest.raises(ValueError, match="single directory name"):
        TestLocalAssetStorage(subdir="_expectation/local")


def test_test_local_without_conftest_or_testpaths_raises() -> None:
    # Arrange - neither instantiated in a conftest.py nor configured with testpaths
    storage = TestLocalAssetStorage()

    # Act & Assert
    with pytest.raises(FileNotFoundError, match="no directories to scan.*testpaths"):
        storage.asset_dir("pkg.test_file.py--test_func", InRepoFreezeContext)


def test_test_local_reconstruct_no_separator_returns_none(tmp_path: Path) -> None:
    storage = _create_test_local_storage(tmp_path)
    result = storage._reconstruct_from_test_id("custom_id_without_separator")
    assert result is None


def test_test_local_reconstruct_no_dot_returns_none(tmp_path: Path) -> None:
    storage = _create_test_local_storage(tmp_path)
    result = storage._reconstruct_from_test_id("nodot--test_func")
    assert result is None


def test_test_local_reconstruct_file_not_exists_returns_none(tmp_path: Path) -> None:
    storage = _create_test_local_storage(tmp_path)
    result = storage._reconstruct_from_test_id("nonexistent.test_file.py--test_func")
    assert result is None


def test_test_local_reconstruct_file_exists(tmp_path: Path) -> None:
    storage = _create_test_local_storage(tmp_path)
    test_file = tmp_path / "subdir" / "test_example.py"
    test_file.parent.mkdir(parents=True, exist_ok=True)
    test_file.write_text("# test file")

    result = storage._reconstruct_from_test_id("subdir.test_example.py--test_func")
    assert result == test_file


def test_test_local_scan_pointer_exact_match(tmp_path: Path) -> None:
    storage = _create_test_local_storage(tmp_path)
    asset_dir = tmp_path / "_expectation"
    asset_dir.mkdir()
    (asset_dir / "my_test_id.json").write_text("{}")

    result_local = storage._scan_for_asset_dir("my_test_id", LocalFreezeContext)
    result_s3 = storage._scan_for_asset_dir("my_test_id", S3FreezeContext)
    assert result_local == asset_dir
    assert result_s3 == asset_dir


def test_test_local_scan_pointer_with_asset_key(tmp_path: Path) -> None:
    storage = _create_test_local_storage(tmp_path)
    asset_dir = tmp_path / "_expectation"
    asset_dir.mkdir()
    (asset_dir / "my_test_id--asset_key.json").write_text("{}")

    result_local = storage._scan_for_asset_dir("my_test_id", LocalFreezeContext)
    result_s3 = storage._scan_for_asset_dir("my_test_id", S3FreezeContext)
    assert result_local == asset_dir
    assert result_s3 == asset_dir


def test_test_local_scan_directory_exact_match(tmp_path: Path) -> None:
    storage = _create_test_local_storage(tmp_path)
    asset_dir = tmp_path / "_expectation"
    asset_dir.mkdir()
    (asset_dir / "my_test_id").mkdir()

    result = storage._scan_for_asset_dir("my_test_id", InRepoFreezeContext)
    assert result == asset_dir


def test_test_local_scan_directory_with_asset_key(tmp_path: Path) -> None:
    storage = _create_test_local_storage(tmp_path)
    asset_dir = tmp_path / "_expectation"
    asset_dir.mkdir()
    (asset_dir / "my_test_id--some_key").mkdir()

    result = storage._scan_for_asset_dir("my_test_id", InRepoFreezeContext)
    assert result == asset_dir


def test_test_local_scan_no_candidates_raises(tmp_path: Path) -> None:
    storage = _create_test_local_storage(tmp_path)

    with pytest.raises(
        FileNotFoundError,
        match="Cannot resolve asset directory.*no assets found",
    ):
        storage._scan_for_asset_dir("nonexistent_test_id", InRepoFreezeContext)


def test_test_local_scan_ambiguous_candidates_raises(tmp_path: Path) -> None:
    storage = _create_test_local_storage(tmp_path)
    dir1 = tmp_path / "subdir1" / "_expectation"
    dir2 = tmp_path / "subdir2" / "_expectation"
    dir1.mkdir(parents=True)
    dir2.mkdir(parents=True)
    (dir1 / "ambiguous_test").mkdir()
    (dir2 / "ambiguous_test").mkdir()

    with pytest.raises(
        ValueError,
        match="Ambiguous asset directory.*found assets in multiple directories",
    ):
        storage._scan_for_asset_dir("ambiguous_test", InRepoFreezeContext)


def test_test_local_scan_ambiguous_across_scan_roots_raises(tmp_path: Path) -> None:
    # Arrange
    root_a, root_b = tmp_path / "a", tmp_path / "b"
    for scan_root in (root_a, root_b):
        (scan_root / "_expectation" / "ambiguous_test").mkdir(parents=True)
    storage = _create_test_local_storage(root_a, root_b)

    # Act & Assert
    with pytest.raises(ValueError, match="Ambiguous asset directory"):
        storage._scan_for_asset_dir("ambiguous_test", InRepoFreezeContext)


# ------------------------------------------------------------------------------
# map_test_id
# ------------------------------------------------------------------------------


def test_central_storage_map_test_id_returns_identity() -> None:
    storage = CentralAssetStorage(path=Path("/tmp"))
    assert storage.map_test_id("foo.bar.py--test_baz") == "foo.bar.py--test_baz"


def test_test_local_map_test_id_default_returns_identity(tmp_path: Path) -> None:
    storage = _create_test_local_storage(tmp_path)
    assert storage.map_test_id("foo.bar.py--test_baz") == "foo.bar.py--test_baz"


def test_test_local_map_test_id_with_fn(tmp_path: Path) -> None:
    storage = _create_test_local_storage(
        tmp_path, map_test_id_fn=lambda test_id: test_id.upper()
    )
    assert storage.map_test_id("foo.bar.py--test_baz") == "FOO.BAR.PY--TEST_BAZ"


def test_test_local_scan_uses_mapped_name(tmp_path: Path) -> None:
    storage = _create_test_local_storage(tmp_path, map_test_id_fn=stem_test_id)
    asset_dir = tmp_path / "_expectation"
    asset_dir.mkdir()
    (asset_dir / "test_mod--test_func").mkdir()

    result = storage._scan_for_asset_dir(
        "pkg.test_mod.py--test_func", InRepoFreezeContext
    )
    assert result == asset_dir


# ------------------------------------------------------------------------------
# stem_test_id
# ------------------------------------------------------------------------------


def test_stem_test_id_standard() -> None:
    assert stem_test_id("path.to.test_file.py--test_name") == "test_file--test_name"


def test_stem_test_id_single_segment() -> None:
    assert stem_test_id("test_file.py--test_name") == "test_file--test_name"


def test_stem_test_id_custom_id_unchanged() -> None:
    assert stem_test_id("my_custom_id") == "my_custom_id"


def test_stem_test_id_no_dot_in_path_part() -> None:
    assert stem_test_id("nodot--test_func") == "nodot--test_func"
