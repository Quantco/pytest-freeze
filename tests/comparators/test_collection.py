# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

import json
from pathlib import Path

import dataframely as dy
import polars as pl
import pytest
from dataframely.testing import create_collection, create_schema
from diffly.testing import assert_collection_equal
from upath import UPath

from pytest_freeze._utils import join_asset_name
from pytest_freeze.comparators.collection import CollectionComparator


@pytest.mark.parametrize(
    ("asset_key", "name"),
    [(None, None), ("test", "test")],
    ids=["none", "test"],
)
def test_asset_name(asset_key: str | None, name: str | None) -> None:
    assert CollectionComparator.asset_name(asset_key=asset_key) == name


def test_assertion(tmp_upath: UPath) -> None:
    # Arrange
    comparator = CollectionComparator()
    schema = create_schema("test", {"a": dy.Integer(primary_key=True)})
    collection = create_collection("test", {"first": schema})

    # Act
    path = join_asset_name(tmp_upath, CollectionComparator.asset_name())
    comparator.freeze_asset(collection.create_empty(), path)

    # Assert
    comparator.assert_asset_equal(collection.create_empty(), path)
    with pytest.raises(AssertionError):
        comparator.assert_asset_equal(collection.sample(), path)


def test_load_asset(tmp_path: Path) -> None:
    # Arrange
    asset_dir = tmp_path / "test_asset"
    asset_dir.mkdir()
    schema = create_schema("test", {"a": dy.Integer(primary_key=True)})
    collection_type = create_collection("test", {"first": schema})
    CollectionComparator().freeze_asset(
        collection_type.create_empty(), UPath(asset_dir)
    )

    # Act
    loaded = CollectionComparator._load_asset(
        UPath(asset_dir), value_class=collection_type
    )

    # Assert
    assert_collection_equal(collection_type.create_empty(), loaded)


def test_load_asset_without_value_class_raises(tmp_path: Path) -> None:
    # Arrange
    asset_dir = tmp_path / "test_asset"
    asset_dir.mkdir()
    schema = create_schema("test", {"a": dy.Integer(primary_key=True)})
    collection_type = create_collection("test", {"first": schema})
    CollectionComparator().freeze_asset(
        collection_type.create_empty(), UPath(asset_dir)
    )

    # Act & Assert
    with pytest.raises(ValueError, match="requires value_class to be specified"):
        CollectionComparator._load_asset(UPath(asset_dir))


def test_component_iterator() -> None:
    # Arrange
    schema_a = create_schema("a", {"id": dy.UInt32(primary_key=True)})
    schema_b = create_schema("b", {"id": dy.UInt32(primary_key=True)})
    collection_type = create_collection("c", {"a": schema_a, "b": schema_b})
    collection = collection_type.validate(
        {
            "a": pl.LazyFrame({"id": [1, 2]}),
            "b": pl.LazyFrame({"id": [3, 4]}),
        },
        cast=True,
    )

    # Act
    components = list(CollectionComparator().component_iterator(collection))

    # Assert
    assert [path for _, path in components] == [UPath("a.parquet"), UPath("b.parquet")]
    members = collection.to_dict()
    assert components[0][0].collect().equals(members["a"].collect())
    assert components[1][0].collect().equals(members["b"].collect())


def test_update_asset_if_needed_preserves_primary_key_metadata(
    tmp_path: Path,
) -> None:
    # Arrange: a collection with two members, both with primary keys.
    schema_a = create_schema(
        "a", {"id": dy.UInt32(primary_key=True), "val": dy.Int32()}
    )
    schema_b = create_schema(
        "b", {"id": dy.UInt32(primary_key=True), "text": dy.String()}
    )
    collection_type = create_collection("c", {"a": schema_a, "b": schema_b})

    original = collection_type.validate(
        {
            "a": pl.LazyFrame({"id": [1, 2], "val": [10, 20]}),
            "b": pl.LazyFrame({"id": [1, 2], "text": ["x", "y"]}),
        },
        cast=True,
    )
    modified = collection_type.validate(
        {
            "a": pl.LazyFrame({"id": [1, 2], "val": [10, 20]}),  # unchanged
            "b": pl.LazyFrame({"id": [1, 2], "text": ["x", "z"]}),  # changed
        },
        cast=True,
    )

    src = UPath(tmp_path) / "src"
    dst = UPath(tmp_path) / "dst"
    comparator = CollectionComparator()
    # Initial freeze: Write collection members with primary-key metadata.
    comparator.freeze_asset(original, src)

    # Act
    update_executed, unmodified_paths = comparator.update_asset_if_needed(
        modified, src_path=src, dst_path=dst
    )

    # Assert: the update happened, the unchanged member was skipped, and the
    # rewritten member still carries the primary-key metadata.
    assert update_executed
    assert unmodified_paths == [UPath("a.parquet")]
    assert not (dst / "a.parquet").exists()

    rewritten = dst / "b.parquet"
    assert rewritten.exists()
    metadata = pl.read_parquet_metadata(str(rewritten))
    assert "primary_key" in metadata
    assert json.loads(metadata["primary_key"]) == ["id"]
