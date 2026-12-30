# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

# Freeze tests exercising the in-repo context with polars/dataframely assets. These
# require the optional dependencies (polars, dataframely) and are therefore kept
# separate from ``test_in_repo.py``, which must run without them.

from pathlib import Path

import polars as pl
from pytest import Pytester

from pytest_freeze._testing import in_repo_context_conftest


def test_minimal_updates(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    import polars as pl
    from pytest_freeze import FreezeAssertion

    def test_multiple(assert_freeze: FreezeAssertion) -> None:
        df = pl.DataFrame({"a": range(1000)}).select(pl.col("a").shuffle())
        assert_freeze(df, asset_key="hello")
        assert_freeze("world", asset_key="world")
    """)

    # Update the freeze assets and record the raw bytes
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1)

    asset_file_hello = (
        tmp_path / "test_minimal_updates.py--test_multiple--hello" / "hello.parquet"
    )
    asset_file_world = (
        tmp_path / "test_minimal_updates.py--test_multiple--world" / "world.txt"
    )
    bytes_hello = asset_file_hello.read_bytes()
    bytes_world = asset_file_world.read_bytes()

    # Act: Update the "world" asset and re-run the update
    pytester.makepyfile("""
    import polars as pl
    from pytest_freeze import FreezeAssertion

    def test_multiple(assert_freeze: FreezeAssertion) -> None:
        df = pl.DataFrame({"a": range(1000)}).select(pl.col("a").shuffle())
        assert_freeze(df, asset_key="hello")
        assert_freeze("world-new", asset_key="world")
    """)
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1)

    # Assert: Check that only the "world" asset was updated and the parquet file is
    # byte-equal (despite changing order because the assert still succeeds)
    assert asset_file_hello.read_bytes() == bytes_hello
    assert asset_file_world.read_bytes() != bytes_world


def test_minimal_updates_directory(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    import dataframely as dy
    import polars as pl
    from dataframely.testing import create_schema, create_collection
    from pytest_freeze import FreezeAssertion

    def test_multiple(assert_freeze: FreezeAssertion) -> None:
        schema = create_schema("test", {"a": dy.Integer(primary_key=True)})
        collection = create_collection("test", {"first": schema})
        assert_freeze(collection.create_empty(), asset_key="hello")
        assert_freeze("world", asset_key="world")
    """)

    # Update the freeze assets
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1)

    # Assert that all files exist
    base_path_hello = (
        tmp_path / "test_minimal_updates_directory.py--test_multiple--hello"
    )
    base_path_world = (
        tmp_path / "test_minimal_updates_directory.py--test_multiple--world"
    )
    assert (base_path_world / "world.txt").is_file()
    assert (base_path_hello / "hello" / "first.parquet").is_file()

    # Act: Update the "world" asset and re-run the update
    pytester.makepyfile("""
    import dataframely as dy
    import polars as pl
    from dataframely.testing import create_schema, create_collection
    from pytest_freeze import FreezeAssertion

    def test_multiple(assert_freeze: FreezeAssertion) -> None:
        schema = create_schema("test", {"a": dy.Integer(primary_key=True)})
        collection = create_collection("test", {"first": schema})
        assert_freeze(collection.create_empty(), asset_key="hello")
        assert_freeze("world-new", asset_key="world")
    """)
    result = pytester.runpytest("--freeze-update")

    # Assert that the update passed
    result.assert_outcomes(passed=1)

    # Assert that all files still exist
    assert (base_path_world / "world.txt").is_file()
    assert (base_path_hello / "hello" / "first.parquet").is_file()


def test_minimal_updates_composite(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    import dataframely as dy
    import polars as pl
    from dataframely.testing import create_schema, create_collection
    from pytest_freeze import FreezeAssertion

    def test_multiple(assert_freeze: FreezeAssertion) -> None:
        schema = create_schema("test", {"a": dy.Integer(primary_key=True)})
        collection = create_collection("test", {"first": schema, "second": schema})
        assert_freeze(collection.validate({
            "first": pl.DataFrame({"a": [1, 2, 3]}),
            "second": pl.DataFrame({"a": [4, 5, 6]}),
        }), asset_key="collection_one")
        assert_freeze(collection.validate({
            "first": pl.DataFrame({"a": [11, 12, 13]}),
            "second": pl.DataFrame({"a": [14, 15, 16]}),
        }), asset_key="collection_two")
    """)

    # Update the freeze assets
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1)

    # Assert that all files exist
    base_path_one = (
        tmp_path / "test_minimal_updates_composite.py--test_multiple--collection_one"
    )
    base_path_two = (
        tmp_path / "test_minimal_updates_composite.py--test_multiple--collection_two"
    )
    assert (base_path_one / "collection_one" / "first.parquet").is_file()
    assert (base_path_one / "collection_one" / "second.parquet").is_file()
    assert (base_path_two / "collection_two" / "first.parquet").is_file()
    assert (base_path_two / "collection_two" / "second.parquet").is_file()

    # Act: Update the "second" asset and re-run the update
    pytester.makepyfile("""
    import dataframely as dy
    import polars as pl
    from dataframely.testing import create_schema, create_collection
    from pytest_freeze import FreezeAssertion

    def test_multiple(assert_freeze: FreezeAssertion) -> None:
        schema = create_schema("test", {"a": dy.Integer(primary_key=True)})
        collection = create_collection("test", {"first": schema, "second": schema})
        assert_freeze(collection.validate({
            "first": pl.DataFrame({"a": [3, 2, 1]}),
            "second": pl.DataFrame({"a": [400, 500, 600]}),
        }), asset_key="collection_one")
        assert_freeze(collection.validate({
            "first": pl.DataFrame({"a": [13, 12, 11]}),
            "second": pl.DataFrame({"a": [16, 15, 14]}),
        }), asset_key="collection_two")
    """)
    result = pytester.runpytest_inprocess("--freeze-update")

    # Assert that the update passed
    result.assert_outcomes(passed=1)

    # Assert that all files still exist
    assert (base_path_one / "collection_one" / "first.parquet").is_file()
    assert (base_path_one / "collection_one" / "second.parquet").is_file()
    assert (base_path_two / "collection_two" / "first.parquet").is_file()
    assert (base_path_two / "collection_two" / "second.parquet").is_file()
    # Assert that collection_one/first and collection_two not rewritten (order did not change)
    assert pl.read_parquet(base_path_one / "collection_one" / "first.parquet")[
        "a"
    ].to_list() == [1, 2, 3]
    assert pl.read_parquet(base_path_two / "collection_two" / "first.parquet")[
        "a"
    ].to_list() == [11, 12, 13]
    assert pl.read_parquet(base_path_two / "collection_two" / "second.parquet")[
        "a"
    ].to_list() == [14, 15, 16]


def test_minimal_updates_composite_no_asset_key(
    pytester: Pytester, tmp_path: Path
) -> None:
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    import dataframely as dy
    import polars as pl
    from dataframely.testing import create_schema, create_collection
    from pytest_freeze import FreezeAssertion

    def test_multiple(assert_freeze: FreezeAssertion) -> None:
        schema = create_schema("test", {"a": dy.Integer(primary_key=True)})
        collection = create_collection("test", {"first": schema, "second": schema})
        assert_freeze(collection.validate({
            "first": pl.DataFrame({"a": [1, 2, 3]}),
            "second": pl.DataFrame({"a": [4, 5, 6]}),
        }))
    """)

    # Update the freeze assets
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1)

    # Assert that all files exist
    base_path = (
        tmp_path / "test_minimal_updates_composite_no_asset_key.py--test_multiple"
    )
    assert (base_path / "first.parquet").is_file()
    assert (base_path / "second.parquet").is_file()

    # Act: Update the "second" asset and re-run the update
    pytester.makepyfile("""
    import dataframely as dy
    import polars as pl
    from dataframely.testing import create_schema, create_collection
    from pytest_freeze import FreezeAssertion

    def test_multiple(assert_freeze: FreezeAssertion) -> None:
        schema = create_schema("test", {"a": dy.Integer(primary_key=True)})
        collection = create_collection("test", {"first": schema, "second": schema})
        assert_freeze(collection.validate({
            "first": pl.DataFrame({"a": [3, 2, 1]}),
            "second": pl.DataFrame({"a": [400, 500, 600]}),
        }))
    """)
    result = pytester.runpytest("--freeze-update")

    # Assert that the update passed
    result.assert_outcomes(passed=1)

    # Assert that all files still exist
    base_path = (
        tmp_path / "test_minimal_updates_composite_no_asset_key.py--test_multiple"
    )
    assert (base_path / "first.parquet").is_file()
    assert (base_path / "second.parquet").is_file()
    # Assert that first is not rewritten (order did not change)
    assert pl.read_parquet(base_path / "first.parquet")["a"].to_list() == [1, 2, 3]


def test_no_changes(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    import dataframely as dy
    import polars as pl
    from dataframely.testing import create_schema, create_collection
    from pytest_freeze import FreezeAssertion

    def test_no_changes(assert_freeze: FreezeAssertion) -> None:
        schema = create_schema("test", {"a": dy.Integer(primary_key=True)})
        collection = create_collection("test", {"first": schema})
        assert_freeze(collection.create_empty(), asset_key="hello")
    """)

    # Update the freeze assets
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1)

    # Assert that all files exist
    base_path = tmp_path / "test_no_changes.py--test_no_changes--hello"
    assert (base_path / "hello" / "first.parquet").is_file()

    # Act: Re-run the update without any changes
    result = pytester.runpytest("--freeze-update")

    # Assert that the update passed
    result.assert_outcomes(passed=1)

    # Assert that all files still exist
    assert (base_path / "hello" / "first.parquet").is_file()
