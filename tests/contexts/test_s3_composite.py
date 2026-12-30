# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

# Freeze tests exercising the S3 context with polars/dataframely assets. These require
# the optional dependencies (polars, dataframely) and are therefore kept separate from
# ``test_s3.py``, which must run without them.

from pathlib import Path

from pytest import Pytester
from upath import UPath

from pytest_freeze._context._base import AssetPointer


def conftest(tmp_path: Path, s3_tmp_path: UPath) -> str:
    return f"""
    from pathlib import Path
    from pytest_freeze import CentralAssetStorage, S3FreezeContext, register_context

    def pytest_freeze_configure() -> None:
        register_context(
            "s3",
            S3FreezeContext,
            storage=CentralAssetStorage(path=Path({str(tmp_path / "pointer")!r})),
            s3_path="{str(s3_tmp_path)}",
        )
    """


def test_composite_update_no_changes(
    pytester: Pytester, tmp_path: Path, s3_tmp_path: UPath
) -> None:
    # Arrange
    pytester.makeconftest(conftest(tmp_path, s3_tmp_path))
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

    # Assert that pointer file exists
    pointer_file = (
        tmp_path
        / "pointer"
        / "test_composite_update_no_changes.py--test_no_changes--hello.json"
    )
    assert pointer_file.is_file()
    # Assert that the data file exists
    pointer = AssetPointer.read(pointer_file)
    assert (pointer.freeze_path / "hello" / "first.parquet").is_file()

    # Act: Re-run the update without any changes
    result = pytester.runpytest("--freeze-update")

    # Assert that the update passed
    result.assert_outcomes(passed=1)

    # Assert that pointer files still exists
    assert pointer_file.is_file()
    # Assert that the data file still exists
    new_pointer = AssetPointer.read(pointer_file)
    assert (new_pointer.freeze_path / "hello" / "first.parquet").is_file()
    # Assert that the pointer has not changed
    assert new_pointer.freeze_path == pointer.freeze_path
