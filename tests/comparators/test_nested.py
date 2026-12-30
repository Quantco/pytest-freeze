# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from datetime import date, datetime, time
from pathlib import Path

import pytest
from pydantic import BaseModel
from pytest import Pytester
from upath import UPath

from pytest_freeze._utils import join_asset_name
from pytest_freeze.comparators.nested import NestedTypeComparator, NestedValue


class SimpleModel(BaseModel):
    name: str
    value: int


@pytest.mark.parametrize(
    ("asset_key", "name"),
    [
        (None, "nested.json"),
        ("test", "test.json"),
    ],
)
def test_asset_name(asset_key: str | None, name: str) -> None:
    assert NestedTypeComparator.asset_name(asset_key=asset_key) == name


@pytest.mark.parametrize(
    "value",
    [
        {"foo": 1, "bar": {"foo": 2}},
        [1, 2, {"foo": "bar"}],
        {"pi": 3.14, "nested": {"half": 0.5}},
        [1.0, 2.5, {"ratio": 0.1}],
        {"flag": True, "nested": {"active": False}},
        [True, False, {"ok": True}],
        {"value": None, "nested": {"empty": None}},
        [None, 1, {"missing": None}],
        {"mixed": 1, "pi": 3.14, "flag": True, "empty": None, "name": "test"},
    ],
)
def test_assertion(tmp_upath: UPath, value: dict | list) -> None:
    # Arrange
    comparator = NestedTypeComparator()

    # Act
    path = join_asset_name(tmp_upath, NestedTypeComparator.asset_name())
    comparator.freeze_asset(value, path)

    # Assert
    comparator.assert_asset_equal(value, path)
    with pytest.raises(AssertionError):
        comparator.assert_asset_equal({"foo": 1, "bar": 2}, path)


def test_assert_asset_equal_added_line_shows_plus(
    pytester: Pytester, tmp_path: Path
) -> None:
    # Arrange
    asset_path = join_asset_name(UPath(tmp_path), NestedTypeComparator.asset_name())
    NestedTypeComparator().freeze_asset([1, 2], asset_path)

    # Act: add one element to the list
    pytester.makepyfile(f"""
from upath import UPath
from pytest_freeze.comparators.nested import NestedTypeComparator

def test_it() -> None:
    NestedTypeComparator().assert_asset_equal([1, 2, 3], UPath({str(asset_path)!r}))
""")
    result = pytester.runpytest("-vv")

    # Assert: The added element should appear as '+' in the diff, not '-'
    result.assert_outcomes(failed=1)
    diff_lines = [
        line
        for line in result.stdout.lines
        if "3" in line and line.startswith("E") and line[1:].lstrip()[:1] in ("+", "-")
    ]
    assert diff_lines, (
        "Expected 3 to appear as a diff line ('+' or '-'), the test setup might be wrong"
    )
    assert diff_lines[0][1:].lstrip()[0] == "+"


def test_load_asset(tmp_path: Path) -> None:
    # Arrange
    freeze_path = tmp_path / "test_asset"
    freeze_path.mkdir()
    asset_path = join_asset_name(UPath(freeze_path), NestedTypeComparator.asset_name())
    NestedTypeComparator().freeze_asset({"key": "value"}, asset_path)

    # Act
    loaded = NestedTypeComparator._load_asset(asset_path)

    # Assert
    assert loaded == {"key": "value"}


def test_dict_with_basemodel(tmp_upath: UPath) -> None:
    # Arrange
    comparator = NestedTypeComparator()
    value: NestedValue = {"model": SimpleModel(name="test", value=42), "other": "data"}

    # Act
    path = join_asset_name(tmp_upath, NestedTypeComparator.asset_name())
    comparator.freeze_asset(value, path)

    # Assert - same model instance should pass
    comparator.assert_asset_equal(value, path)
    # Different model instance with same data should also pass
    comparator.assert_asset_equal(
        {"model": SimpleModel(name="test", value=42), "other": "data"}, path
    )
    # Different model data should fail
    with pytest.raises(AssertionError):
        comparator.assert_asset_equal(
            {"model": SimpleModel(name="other", value=42), "other": "data"}, path
        )


def test_list_with_basemodel(tmp_upath: UPath) -> None:
    # Arrange
    comparator = NestedTypeComparator()
    value = [SimpleModel(name="first", value=1), SimpleModel(name="second", value=2)]

    # Act
    path = join_asset_name(tmp_upath, NestedTypeComparator.asset_name())
    comparator.freeze_asset(value, path)

    # Assert
    comparator.assert_asset_equal(value, path)
    with pytest.raises(AssertionError):
        comparator.assert_asset_equal(
            [SimpleModel(name="first", value=1), SimpleModel(name="changed", value=2)],
            path,
        )


def test_nested_dict_with_basemodel(tmp_upath: UPath) -> None:
    # Arrange
    comparator = NestedTypeComparator()
    value = {"outer": {"inner": SimpleModel(name="nested", value=99)}}

    # Act
    path = join_asset_name(tmp_upath, NestedTypeComparator.asset_name())
    comparator.freeze_asset(value, path)

    # Assert
    comparator.assert_asset_equal(value, path)


@pytest.mark.parametrize(
    "value",
    [
        (1, 2, 3),
        {"key": (1, 2)},
        ({"a": 1}, {"b": 2}),
    ],
)
def test_tuple(tmp_upath: UPath, value: tuple | dict) -> None:
    # Arrange
    comparator = NestedTypeComparator()
    path = join_asset_name(tmp_upath, NestedTypeComparator.asset_name())

    # Act
    comparator.freeze_asset(value, path)

    # Assert
    comparator.assert_asset_equal(value, path)


def test_tuple_with_basemodel(tmp_upath: UPath) -> None:
    # Arrange
    comparator = NestedTypeComparator()
    value = (SimpleModel(name="first", value=1), SimpleModel(name="second", value=2))

    # Act
    path = join_asset_name(tmp_upath, NestedTypeComparator.asset_name())
    comparator.freeze_asset(value, path)

    # Assert
    comparator.assert_asset_equal(value, path)
    with pytest.raises(AssertionError):
        comparator.assert_asset_equal(
            (SimpleModel(name="first", value=1), SimpleModel(name="changed", value=2)),
            path,
        )


def test_ordered_dict(tmp_upath: UPath) -> None:
    from collections import OrderedDict

    # Arrange
    comparator = NestedTypeComparator()
    value: NestedValue = OrderedDict([("a", 1), ("b", OrderedDict([("c", 2)]))])

    # Act
    path = join_asset_name(tmp_upath, NestedTypeComparator.asset_name())
    comparator.freeze_asset(value, path)

    # Assert
    comparator.assert_asset_equal(value, path)


def test_string_not_exploded(tmp_upath: UPath) -> None:
    # Arrange
    comparator = NestedTypeComparator()
    value = {"greeting": "hello"}

    # Act
    path = join_asset_name(tmp_upath, NestedTypeComparator.asset_name())
    comparator.freeze_asset(value, path)

    # Assert - string should remain as "hello", not ["h", "e", "l", "l", "o"]
    comparator.assert_asset_equal(value, path)


def test_load_asset_with_basemodel_returns_dict(tmp_path: Path) -> None:
    # Arrange
    freeze_path = tmp_path / "test_asset"
    freeze_path.mkdir()
    asset_path = join_asset_name(UPath(freeze_path), NestedTypeComparator.asset_name())
    NestedTypeComparator().freeze_asset(
        {"model": SimpleModel(name="test", value=42)}, asset_path
    )

    # Act
    loaded = NestedTypeComparator._load_asset(asset_path)

    # Assert - loaded data is a plain dict, not a BaseModel
    assert loaded == {"model": {"name": "test", "value": 42}}
    assert isinstance(loaded, dict)
    assert isinstance(loaded["model"], dict)


class DatetimeModel(BaseModel):
    created_at: datetime
    updated_at: date
    alarm: time


def test_basemodel_with_datetime_fields(tmp_upath: UPath) -> None:
    """Datetime/date/time fields require mode='json' to serialize as ISO strings."""
    # Arrange
    comparator = NestedTypeComparator()
    value: NestedValue = {
        "event": DatetimeModel(
            created_at=datetime(2025, 1, 15, 10, 30, 0),
            updated_at=date(2025, 1, 15),
            alarm=time(10, 30, 0),
        )
    }

    # Act
    path = join_asset_name(tmp_upath, NestedTypeComparator.asset_name())
    comparator.freeze_asset(value, path)

    # Assert
    comparator.assert_asset_equal(value, path)


def test_list_of_basemodels_with_datetime_fields(tmp_upath: UPath) -> None:
    """List of models with datetime fields exercises mode='json' per element."""
    # Arrange
    comparator = NestedTypeComparator()
    value = [
        DatetimeModel(
            created_at=datetime(2025, 1, 1, 0, 0, 0),
            updated_at=date(2025, 1, 1),
            alarm=time(8, 0, 0),
        ),
        DatetimeModel(
            created_at=datetime(2025, 12, 31, 23, 59, 59),
            updated_at=date(2025, 12, 31),
            alarm=time(23, 59, 59),
        ),
    ]

    # Act
    path = join_asset_name(tmp_upath, NestedTypeComparator.asset_name())
    comparator.freeze_asset(value, path)

    # Assert
    comparator.assert_asset_equal(value, path)
