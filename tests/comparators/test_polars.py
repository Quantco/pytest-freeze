# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from pathlib import Path

import dataframely as dy
import polars as pl
import pytest
from dataframely.testing import create_schema
from polars.testing import assert_frame_equal
from upath import UPath

from pytest_freeze._utils import join_asset_name
from pytest_freeze.cli.compare._comparison import _read_primary_key
from pytest_freeze.comparators.polars import PolarsComparator


class _TestSchema(dy.Schema):
    a = dy.Integer()


@pytest.mark.parametrize(
    ("asset_key", "name"),
    [
        (None, "df.parquet"),
        ("test", "test.parquet"),
    ],
)
def test_asset_name(asset_key: str | None, name: str) -> None:
    assert PolarsComparator.asset_name(asset_key=asset_key) == name


@pytest.mark.parametrize("df_type", [pl.DataFrame, pl.LazyFrame])
def test_assertion_schema(
    tmp_upath: UPath, df_type: type[pl.DataFrame] | type[pl.LazyFrame]
) -> None:
    # Arrange
    schema = create_schema(
        "test",
        {
            "a": dy.Integer(primary_key=True),
            "b": dy.String(nullable=False, max_length=5),
        },
    )
    comparator = PolarsComparator(schema=schema)

    # Act
    df: pl.DataFrame | pl.LazyFrame = schema.sample(100).with_columns(
        pl.all().sort_by(pl.int_range(pl.len()).shuffle())
    )
    if df_type == pl.LazyFrame:
        df = df.lazy()
    path = join_asset_name(tmp_upath, PolarsComparator.asset_name())
    comparator.freeze_asset(df, path)

    # Assert
    comparator.assert_asset_equal(df, path)


@pytest.mark.parametrize("df_type", [pl.DataFrame, pl.LazyFrame])
def test_assertion_check_row_order(
    tmp_upath: UPath, df_type: type[pl.DataFrame] | type[pl.LazyFrame]
) -> None:
    # Arrange
    comparator = PolarsComparator(check_row_order=True)

    # Act
    df = df_type({"a": range(100)}).select(pl.col("a").shuffle())
    path = join_asset_name(tmp_upath, PolarsComparator.asset_name())
    comparator.freeze_asset(df, path)

    # Assert
    if df_type == pl.DataFrame:
        comparator.assert_asset_equal(df, path)
    else:
        with pytest.raises(AssertionError):
            comparator.assert_asset_equal(df, path)


@pytest.mark.parametrize("check_row_order", [True, False])
@pytest.mark.parametrize("check_dtypes", [True, False])
def test_assertion_check_dtypes(
    tmp_upath: UPath, check_row_order: bool, check_dtypes: bool
) -> None:
    # Arrange
    comparator = PolarsComparator(
        primary_key=["a"], check_row_order=check_row_order, check_dtypes=check_dtypes
    )

    # Act
    frozen = pl.DataFrame({"a": [1, 2, 3]}, schema={"a": pl.Int64})
    path = join_asset_name(tmp_upath, PolarsComparator.asset_name())
    comparator.freeze_asset(frozen, path)

    # Assert
    df = frozen.cast({"a": pl.Int32})
    if check_dtypes:
        with pytest.raises(AssertionError):
            comparator.assert_asset_equal(df, path)
    else:
        comparator.assert_asset_equal(df, path)


@pytest.mark.parametrize("df_type", [pl.DataFrame, pl.LazyFrame])
def test_assertion_schema_without_primary_key_goes_through(
    tmp_upath: UPath, df_type: type[pl.DataFrame] | type[pl.LazyFrame]
) -> None:
    # Arrange: A schema that does not define any primary key columns.
    schema = create_schema("test", {"a": dy.Integer()})
    comparator = PolarsComparator(schema=schema)

    # Act
    df: pl.DataFrame | pl.LazyFrame = pl.DataFrame({"a": [1, 2, 3]})
    if df_type == pl.LazyFrame:
        df = df.lazy()
    path = join_asset_name(tmp_upath, PolarsComparator.asset_name())
    comparator.freeze_asset(df, path)

    # Assert
    comparator.assert_asset_equal(df, path)


def test_assertion_schema_without_primary_key_catches_mismatch(
    tmp_upath: UPath,
) -> None:
    # Arrange
    schema = create_schema("test", {"a": dy.Integer()})
    comparator = PolarsComparator(schema=schema)

    # Act
    frozen = pl.DataFrame({"a": [1, 2, 3]})
    path = join_asset_name(tmp_upath, PolarsComparator.asset_name())
    comparator.freeze_asset(frozen, path)

    # Assert
    with pytest.raises(AssertionError):
        comparator.assert_asset_equal(pl.DataFrame({"a": [1, 2, 4]}), path)


def test_comparator_primary_key_included_in_failure_message(
    tmp_upath: UPath,
) -> None:
    # Arrange
    comparator = PolarsComparator(primary_key=["a"])
    frozen = pl.DataFrame({"a": [1, 2, 3], "b": [4, 5, 6]})
    path = join_asset_name(tmp_upath, PolarsComparator.asset_name())
    comparator.freeze_asset(frozen, path)

    # Act
    with pytest.raises(AssertionError) as excinfo:
        comparator.assert_asset_equal(
            pl.DataFrame({"a": [1, 2, 3], "b": [4, 5, 7]}), path
        )

    # Assert: The diffly comparison includes details based on the fallback primary key
    message = str(excinfo.value)
    assert "Primary key: a" in message
    assert "cannot be computed" not in message


def test_string_primary_key_stored_as_list(tmp_upath: UPath) -> None:
    # Arrange
    comparator = PolarsComparator(primary_key="a")
    path = join_asset_name(tmp_upath, PolarsComparator.asset_name())

    # Act
    comparator.freeze_asset(pl.DataFrame({"a": [1, 2, 3]}), path)

    # Assert: The compare CLI reads the primary key as a list of columns
    assert _read_primary_key(path) == ["a"]


def test_invalid_input() -> None:
    schema = create_schema("test", {"a": dy.Integer(primary_key=True)})
    with pytest.raises(ValueError, match=r"No more than one"):
        PolarsComparator(schema=schema, primary_key=["a"])


def test_load_asset(tmp_path: Path) -> None:
    # Arrange
    freeze_path = tmp_path / "test_asset"
    freeze_path.mkdir()
    df = pl.DataFrame({"a": [1]})
    asset_path = join_asset_name(UPath(freeze_path), PolarsComparator.asset_name())
    PolarsComparator().freeze_asset(df, asset_path)

    # Act
    loaded = PolarsComparator._load_asset(asset_path)

    # Assert
    assert isinstance(loaded, pl.LazyFrame)
    assert loaded.collect().equals(df)


def test_load_asset_with_schema(tmp_path: Path) -> None:
    # Arrange
    freeze_path = tmp_path / "test_asset"
    freeze_path.mkdir()
    df = pl.DataFrame({"a": [1]})
    asset_path = join_asset_name(UPath(freeze_path), PolarsComparator.asset_name())
    PolarsComparator(schema=_TestSchema).freeze_asset(df, asset_path)

    # Act
    loaded: dy.LazyFrame[_TestSchema] = PolarsComparator._load_asset(
        asset_path, value_class=_TestSchema
    )

    # Assert
    assert_frame_equal(loaded.collect(), df)


@pytest.mark.parametrize("decimals", [0, 2, 4])
def test_percentage_decimals(tmp_path: Path, decimals: int) -> None:
    class CustomPolarsComparator(PolarsComparator):
        percentage_decimals = decimals

    comparator = CustomPolarsComparator(primary_key=["id"])
    path = UPath(tmp_path / "frame.parquet")
    comparator.freeze_asset(pl.DataFrame({"id": [1, 2, 3], "value": [1, 2, 3]}), path)
    with pytest.raises(AssertionError) as exc:
        comparator.assert_asset_equal(
            pl.DataFrame({"id": [1, 2, 3], "value": [1, 2, 9]}), path
        )
    assert f"{100 / 3:.{decimals}f}%" in str(exc.value)


@pytest.mark.parametrize("top_k", [0, 1, 2])
def test_top_k(tmp_path: Path, top_k: int) -> None:
    class CustomPolarsComparator(PolarsComparator):
        pass

    CustomPolarsComparator.top_k = top_k
    comparator = CustomPolarsComparator(primary_key=["id"])
    path = UPath(tmp_path / "frame.parquet")
    comparator.freeze_asset(
        pl.DataFrame({"id": [1, 2, 3], "value": [10, 10, 30]}), path
    )
    with pytest.raises(AssertionError) as exc:
        comparator.assert_asset_equal(
            pl.DataFrame({"id": [1, 2, 3], "value": [20, 20, 40]}), path
        )
    assert ("10 -> 20" in str(exc.value)) == (top_k >= 1)
    assert ("30 -> 40" in str(exc.value)) == (top_k >= 2)
