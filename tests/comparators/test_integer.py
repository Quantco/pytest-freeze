# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from pathlib import Path

import pytest
from pytest import Pytester
from upath import UPath

from pytest_freeze._utils import join_asset_name
from pytest_freeze.comparators.integer import IntegerComparator


@pytest.mark.parametrize(
    ("asset_key", "name"),
    [
        (None, "value.txt"),
        ("test", "test.txt"),
    ],
)
def test_asset_name(asset_key: str | None, name: str) -> None:
    assert IntegerComparator.asset_name(asset_key=asset_key) == name


def test_assertion(tmp_upath: UPath) -> None:
    # Arrange
    comparator = IntegerComparator()

    # Act
    path = join_asset_name(tmp_upath, IntegerComparator.asset_name())
    comparator.freeze_asset(10, path)

    # Assert
    comparator.assert_asset_equal(10, path)
    with pytest.raises(AssertionError):
        comparator.assert_asset_equal(11, path)


def test_assert_asset_equal_shows_actual_on_left(
    pytester: Pytester, tmp_path: Path
) -> None:
    # Arrange: freeze 1
    asset_path = join_asset_name(UPath(tmp_path), IntegerComparator.asset_name())
    IntegerComparator().freeze_asset(1, asset_path)

    # Act: compare 2 against frozen 1
    pytester.makepyfile(f"""
from upath import UPath
from pytest_freeze.comparators.integer import IntegerComparator

def test_it() -> None:
    IntegerComparator().assert_asset_equal(2, UPath({str(asset_path)!r}))
""")
    result = pytester.runpytest("-vv")

    # Assert: assertion should read "assert 2 == 1" (actual on left), not "assert 1 == 2"
    result.assert_outcomes(failed=1)
    assert_lines = [
        line
        for line in result.stdout.lines
        if "assert 1 == 2" in line or "assert 2 == 1" in line
    ]
    assert assert_lines, (
        "Expected an assertion line with values 1 and 2, the test setup might be wrong"
    )
    assert "assert 2 == 1" in assert_lines[0]


def test_load_asset(tmp_path: Path) -> None:
    # Arrange
    freeze_path = tmp_path / "test_asset"
    freeze_path.mkdir()
    asset_path = join_asset_name(UPath(freeze_path), IntegerComparator.asset_name())
    IntegerComparator().freeze_asset(42, asset_path)

    # Act
    loaded = IntegerComparator._load_asset(asset_path)

    # Assert
    assert loaded == 42
