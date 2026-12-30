# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

# Freeze tests exercising the local context with polars assets. These require the
# optional dependencies (polars) and are therefore kept separate from
# ``test_local.py``, which must run without them.

from pathlib import Path

from pytest import Pytester

from pytest_freeze._context._base import AssetPointer


def conftest(tmp_path: Path) -> str:
    return f"""
    from pathlib import Path
    from pytest_freeze import CentralAssetStorage, LocalFreezeContext, register_context

    def pytest_freeze_configure() -> None:
        register_context(
            "local",
            LocalFreezeContext,
            storage=CentralAssetStorage(path=Path({str(tmp_path / "pointer")!r})),
            local_path=Path({str(tmp_path / "data")!r})
        )
    """


def test_minimal_updates(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange
    pytester.makeconftest(conftest(tmp_path))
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

    pointer_file_hello = (
        tmp_path / "pointer" / "test_minimal_updates.py--test_multiple--hello.json"
    )
    pointer_file_world = (
        tmp_path / "pointer" / "test_minimal_updates.py--test_multiple--world.json"
    )
    pointer_hello = AssetPointer.read(pointer_file_hello)
    pointer_world = AssetPointer.read(pointer_file_world)

    bytes_hello = (pointer_hello.freeze_path / "hello.parquet").read_bytes()
    bytes_world = (pointer_world.freeze_path / "world.txt").read_bytes()
    original_hello_path = pointer_hello.freeze_path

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

    # Assert: Check that only the "world" asset was updated
    # The "hello" pointer should still point to the same freeze path
    pointer_hello_after = AssetPointer.read(pointer_file_hello)
    assert pointer_hello_after.freeze_path == original_hello_path
    assert (
        pointer_hello_after.freeze_path / "hello.parquet"
    ).read_bytes() == bytes_hello

    # The "world" pointer should point to a new freeze path with different content
    pointer_world_after = AssetPointer.read(pointer_file_world)
    assert (pointer_world_after.freeze_path / "world.txt").read_bytes() != bytes_world
