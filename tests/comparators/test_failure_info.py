# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from pathlib import Path

import dataframely as dy
import polars as pl
import pytest
from dataframely.testing import create_collection, create_schema
from upath import UPath

from pytest_freeze._utils import join_asset_name
from pytest_freeze.comparators.failure_info import (
    CollectionFailureInfo,
    CollectionFailureInfoComparator,
    FailureInfoComparator,
)


@pytest.mark.parametrize(
    ("asset_key", "name"),
    [
        (None, "failure.parquet"),
        ("test", "test.parquet"),
    ],
)
def test_asset_name(asset_key: str | None, name: str) -> None:
    assert FailureInfoComparator.asset_name(asset_key=asset_key) == name


def test_assertion(tmp_upath: UPath) -> None:
    # Arrange
    comparator = FailureInfoComparator()
    schema = create_schema("test", {"a": dy.Integer(nullable=False, min=5)})
    df = pl.DataFrame({"a": [2, 4, 6, 8, 10]})

    # Act
    _, failure = schema.filter(df)
    path = join_asset_name(tmp_upath, FailureInfoComparator.asset_name())
    comparator.freeze_asset(failure, path)

    # Assert
    _, failure = schema.filter(df)
    comparator.assert_asset_equal(failure, path)

    _, failure = schema.filter(df.with_columns(pl.col("a") + 1))
    with pytest.raises(AssertionError):
        comparator.assert_asset_equal(failure, path)


def test_load_asset(tmp_path: Path) -> None:
    # Arrange
    freeze_path = tmp_path / "test_asset"
    freeze_path.mkdir()
    schema = create_schema("test", {"a": dy.Integer(nullable=False, min=5)})
    _, failure = schema.filter(pl.DataFrame({"a": [1]}))
    asset_path = join_asset_name(UPath(freeze_path), FailureInfoComparator.asset_name())
    FailureInfoComparator().freeze_asset(failure, asset_path)

    # Act
    loaded = FailureInfoComparator._load_asset(asset_path)

    # Assert
    assert isinstance(loaded, dy.FailureInfo)


# ------------------------------------ COLLECTION ------------------------------------ #


def _filter_collection(
    data: dict[str, list[int]],
) -> CollectionFailureInfo:
    schema = create_schema("test", {"a": dy.Integer(primary_key=True, min=5)})
    collection_type = create_collection("test", {member: schema for member in data})
    result = collection_type.filter(
        {member: pl.LazyFrame({"a": values}) for member, values in data.items()},
        cast=True,
    )
    return CollectionFailureInfo(collection_type, result.failure)


@pytest.mark.parametrize("asset_key", [None, "test"], ids=["none", "test"])
def test_collection_asset_name(asset_key: str | None) -> None:
    # The collection asset *is* the freeze path, so the name mirrors the key
    # (``None`` meaning the whole-directory asset).
    assert CollectionFailureInfoComparator.asset_name(asset_key=asset_key) == asset_key


def test_collection_assertion(tmp_upath: UPath) -> None:
    # Arrange
    comparator = CollectionFailureInfoComparator()
    value = _filter_collection({"first": [2, 6, 8], "second": [4, 5, 6]})

    # Act
    path = join_asset_name(tmp_upath, CollectionFailureInfoComparator.asset_name())
    comparator.freeze_asset(value, path)

    # Assert
    comparator.assert_asset_equal(value, path)

    other = _filter_collection({"first": [1, 2, 3], "second": [4, 5, 6]})
    with pytest.raises(AssertionError):
        comparator.assert_asset_equal(other, path)


def test_collection_load_asset(tmp_path: Path) -> None:
    # Arrange
    freeze_path = UPath(tmp_path) / "test_asset"
    freeze_path.mkdir()
    value = _filter_collection({"first": [2, 6, 8], "second": [4, 5, 6]})
    asset_path = join_asset_name(
        freeze_path, CollectionFailureInfoComparator.asset_name()
    )
    CollectionFailureInfoComparator().freeze_asset(value, asset_path)

    # Act
    loaded = CollectionFailureInfoComparator._load_asset(
        asset_path, value_class=value.collection_type
    )

    # Assert
    assert isinstance(loaded, CollectionFailureInfo)
    assert set(loaded.failures.keys()) == {"first", "second"}
    assert all(
        isinstance(failure, dy.FailureInfo) for failure in loaded.failures.values()
    )


def test_collection_load_asset_skips_missing_optional_member(tmp_path: Path) -> None:
    # Arrange
    class _Schema(dy.Schema):
        a = dy.Integer(primary_key=True, min=5)

    class _Collection(dy.Collection):
        first: dy.LazyFrame[_Schema]
        second: dy.LazyFrame[_Schema] | None

    result = _Collection.filter({"first": pl.LazyFrame({"a": [2, 6, 8]})}, cast=True)
    value = CollectionFailureInfo(_Collection, result.failure)
    asset_path = join_asset_name(
        UPath(tmp_path), CollectionFailureInfoComparator.asset_name()
    )
    CollectionFailureInfoComparator().freeze_asset(value, asset_path)

    # Act
    loaded = CollectionFailureInfoComparator._load_asset(
        asset_path, value_class=_Collection
    )

    # Assert: the optional member without a frozen asset is skipped.
    assert set(loaded.failures.keys()) == {"first"}
