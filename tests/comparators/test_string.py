# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from pathlib import Path

import pytest
from pytest import Pytester
from upath import UPath

from pytest_freeze import CentralAssetStorage, FreezeAssetRef, InRepoFreezeContext
from pytest_freeze._utils import join_asset_name
from pytest_freeze.comparators.string import StringComparator


@pytest.mark.parametrize(
    ("asset_key", "name"),
    [
        (None, "value.txt"),
        ("test", "test.txt"),
    ],
)
def test_asset_name(asset_key: str | None, name: str) -> None:
    assert StringComparator.asset_name(asset_key=asset_key) == name


def test_assertion(tmp_upath: UPath) -> None:
    # Arrange
    comparator = StringComparator()

    # Act
    path = join_asset_name(tmp_upath, StringComparator.asset_name())
    comparator.freeze_asset("test", path)

    # Assert
    comparator.assert_asset_equal("test", path)
    with pytest.raises(AssertionError):
        comparator.assert_asset_equal("test2", path)


def test_assert_asset_equal_added_line_shows_plus(
    pytester: Pytester, tmp_path: Path
) -> None:
    # Arrange: freeze "a\nb\nc"
    asset_path = join_asset_name(UPath(tmp_path), StringComparator.asset_name())
    StringComparator().freeze_asset("a\nb\nc", asset_path)

    # Act: add one line to the string
    pytester.makepyfile(f"""
from upath import UPath
from pytest_freeze.comparators.string import StringComparator

def test_it() -> None:
    StringComparator().assert_asset_equal("a\\nb\\nx\\nc", UPath({str(asset_path)!r}))
""")
    result = pytester.runpytest("-vv")

    # Assert: the added line should appear as '+' in the diff, not '-'
    result.assert_outcomes(failed=1)
    diff_lines = [
        line
        for line in result.stdout.lines
        if "x" in line and line.startswith("E") and line[1:].lstrip()[:1] in ("+", "-")
    ]
    assert diff_lines, (
        "Expected 'x' to appear as a diff line ('+' or '-'), the test setup might be wrong"
    )
    assert diff_lines[0][1:].lstrip()[0] == "+"


def test_load_asset(tmp_path: Path) -> None:
    # Arrange
    freeze_path = tmp_path / "test_asset"
    freeze_path.mkdir()
    asset_path = join_asset_name(UPath(freeze_path), StringComparator.asset_name())
    StringComparator().freeze_asset("test", asset_path)

    # Act
    loaded = StringComparator._load_asset(asset_path)

    # Assert
    assert loaded == "test"


def test_load_asset_prefers_new(tmp_path: Path) -> None:
    # Arrange
    comparator = StringComparator()
    context = InRepoFreezeContext("test", storage=CentralAssetStorage(path=tmp_path))

    # Create original asset
    original_dir = tmp_path / "test_asset"
    original_dir.mkdir(parents=True)
    original_asset_path = join_asset_name(
        UPath(original_dir), StringComparator.asset_name()
    )
    comparator.freeze_asset("original", UPath(original_asset_path))

    # Create .new version with different data
    new_asset_path = original_asset_path.with_suffix(
        f"{original_asset_path.suffix}.new"
    )
    comparator.freeze_asset("new", UPath(new_asset_path))

    # Act
    loaded = StringComparator.load_asset(
        FreezeAssetRef(freeze_context=context, test_id="test_asset")
    )

    # Assert
    assert loaded == "new"


def test_load_asset_ignores_new_when_prefer_new_false(tmp_path: Path) -> None:
    # Arrange
    comparator = StringComparator()
    context = InRepoFreezeContext("test", storage=CentralAssetStorage(path=tmp_path))

    # Create original asset
    original_dir = tmp_path / "test_asset"
    original_dir.mkdir(parents=True)
    original_asset_path = join_asset_name(
        UPath(original_dir), StringComparator.asset_name()
    )
    comparator.freeze_asset("original", UPath(original_asset_path))

    # Create .new version with different data
    new_asset_path = original_asset_path.with_suffix(
        f"{original_asset_path.suffix}.new"
    )
    comparator.freeze_asset("new", UPath(new_asset_path))

    # Act
    loaded = StringComparator.load_asset(
        FreezeAssetRef(freeze_context=context, test_id="test_asset"), prefer_new=False
    )

    # Assert
    assert loaded == "original"


def test_load_asset_raises_when_asset_file_missing(
    tmp_path: Path,
) -> None:
    # Arrange - create asset dir without asset file
    context = InRepoFreezeContext("test", storage=CentralAssetStorage(path=tmp_path))
    original_dir = tmp_path / "test_asset"
    original_dir.mkdir(parents=True)

    # Act & Assert
    with pytest.raises(RuntimeError):
        StringComparator.load_asset(
            FreezeAssetRef(freeze_context=context, test_id="test_asset"),
            prefer_new=False,
        )
