# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from pathlib import Path

import pytest
from pydantic import BaseModel, field_serializer
from pytest import Pytester
from upath import UPath

from pytest_freeze._utils import join_asset_name
from pytest_freeze.comparators.pydantic import PydanticComparator


class SimpleModel(BaseModel):
    name: str
    value: int


class NestedModel(BaseModel):
    inner: SimpleModel
    extra: str


@pytest.mark.parametrize(
    ("asset_key", "name"),
    [
        (None, "model.json"),
        ("test", "test.json"),
    ],
)
def test_asset_name(asset_key: str | None, name: str) -> None:
    assert PydanticComparator.asset_name(asset_key=asset_key) == name


def test_assertion(tmp_upath: UPath) -> None:
    # Arrange
    comparator = PydanticComparator()
    model = SimpleModel(name="test", value=42)

    # Act
    path = join_asset_name(tmp_upath, PydanticComparator.asset_name())
    comparator.freeze_asset(model, path)

    # Assert
    comparator.assert_asset_equal(model, path)
    with pytest.raises(AssertionError):
        comparator.assert_asset_equal(SimpleModel(name="other", value=42), path)


def test_exclude(tmp_upath: UPath) -> None:
    # Arrange
    comparator = PydanticComparator(exclude={"value"})
    model = SimpleModel(name="test", value=42)

    # Act
    path = join_asset_name(tmp_upath, PydanticComparator.asset_name())
    comparator.freeze_asset(model, path)

    # Assert - different value should still pass since it's excluded
    comparator.assert_asset_equal(SimpleModel(name="test", value=43), path)


def test_nested_model(tmp_upath: UPath) -> None:
    # Arrange
    comparator = PydanticComparator()
    model = NestedModel(inner=SimpleModel(name="inner", value=1), extra="data")

    # Act
    path = join_asset_name(tmp_upath, PydanticComparator.asset_name())
    comparator.freeze_asset(model, path)

    # Assert
    comparator.assert_asset_equal(model, path)
    with pytest.raises(AssertionError):
        comparator.assert_asset_equal(
            NestedModel(inner=SimpleModel(name="other", value=1), extra="data"), path
        )


def test_assert_asset_equal_shows_actual_on_left(
    pytester: Pytester, tmp_path: Path
) -> None:
    # Arrange: freeze SimpleModel(name="a", value=42)
    asset_path = join_asset_name(UPath(tmp_path), PydanticComparator.asset_name())
    PydanticComparator().freeze_asset(SimpleModel(name="a", value=42), asset_path)

    # Act: compare SimpleModel(name="a", value=99) (actual) against frozen
    pytester.makepyfile(f"""
from pydantic import BaseModel
from upath import UPath
from pytest_freeze.comparators.pydantic import PydanticComparator

class SimpleModel(BaseModel):
    name: str
    value: int

def test_it() -> None:
    PydanticComparator().assert_asset_equal(SimpleModel(name="a", value=99), UPath({str(asset_path)!r}))
""")
    result = pytester.runpytest("-vv")

    # Assert: actual value (99) should appear as '+' in the diff, not '-'
    result.assert_outcomes(failed=1)
    diff_lines = [
        line
        for line in result.stdout.lines
        if "99" in line and line.startswith("E") and line[1:].lstrip()[:1] in ("+", "-")
    ]
    assert diff_lines, (
        "Expected 99 to appear as a diff line ('+' or '-'), the test setup might be wrong"
    )
    assert diff_lines[0][1:].lstrip()[0] == "+"


def test_lossy_json_serializer(tmp_upath: UPath) -> None:
    class Measurement(BaseModel):
        value: float

        @field_serializer("value", when_used="json")
        def _round(self, value: float) -> float:
            return round(value, 2)

    # Arrange
    comparator = PydanticComparator()
    model = Measurement(value=1.23456)

    # Act
    path = join_asset_name(tmp_upath, PydanticComparator.asset_name())
    comparator.freeze_asset(model, path)

    # Assert - the model matches its own freeze although its JSON is rounded
    comparator.assert_asset_equal(model, path)
    with pytest.raises(AssertionError):
        comparator.assert_asset_equal(Measurement(value=1.5), path)


def test_ignores_set_and_dict_order(tmp_upath: UPath) -> None:
    class Inventory(BaseModel):
        ids: set[int]
        counts: dict[str, int]

    # Arrange
    comparator = PydanticComparator()

    # Act
    path = join_asset_name(tmp_upath, PydanticComparator.asset_name())
    comparator.freeze_asset(Inventory(ids={9, 1}, counts={"a": 1, "b": 2}), path)

    # Assert - same elements in a different order still match
    comparator.assert_asset_equal(Inventory(ids={1, 9}, counts={"b": 2, "a": 1}), path)


def test_assert_asset_equal_shows_json_diff(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange
    asset_path = join_asset_name(UPath(tmp_path), PydanticComparator.asset_name())
    PydanticComparator().freeze_asset(
        NestedModel(inner=SimpleModel(name="inner", value=1), extra="data"), asset_path
    )

    # Act
    pytester.makepyfile(f"""
from pydantic import BaseModel
from upath import UPath
from pytest_freeze.comparators.pydantic import PydanticComparator

class SimpleModel(BaseModel):
    name: str
    value: int

class NestedModel(BaseModel):
    inner: SimpleModel
    extra: str

def test_it() -> None:
    PydanticComparator().assert_asset_equal(
        NestedModel(inner=SimpleModel(name="inner", value=2), extra="data"),
        UPath({str(asset_path)!r}),
    )
""")
    result = pytester.runpytest()

    # Assert - the diff shows the changed line in the format of the asset file
    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines(['E*- *"value": 1', 'E*+ *"value": 2'])


def test_load_asset(tmp_path: Path) -> None:
    # Arrange
    freeze_path = tmp_path / "test_asset"
    freeze_path.mkdir()
    value = SimpleModel(name="test", value=42)
    asset_path = join_asset_name(UPath(freeze_path), PydanticComparator.asset_name())
    PydanticComparator().freeze_asset(value, UPath(asset_path))

    # Act
    loaded = PydanticComparator._load_asset(asset_path, value_class=SimpleModel)

    # Assert
    assert isinstance(loaded, SimpleModel)


def test_load_asset_without_value_class_raises(tmp_path: Path) -> None:
    # Arrange
    freeze_path = tmp_path / "test_asset"
    freeze_path.mkdir()
    value = SimpleModel(name="test", value=42)
    asset_path = join_asset_name(UPath(freeze_path), PydanticComparator.asset_name())
    PydanticComparator().freeze_asset(value, UPath(asset_path))

    # Act & Assert
    with pytest.raises(ValueError, match="requires value_class to be specified"):
        PydanticComparator._load_asset(asset_path)
