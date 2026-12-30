# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

import os
import uuid
from pathlib import Path

from pytest import Pytester
from upath import UPath

from pytest_freeze import S3FreezeContext
from pytest_freeze._context._base import AssetPointer
from pytest_freeze._testing import ONE_KEY_TEST, TWO_KEYS_TEST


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


def conftest_test_local(s3_path: UPath, asset_subdir: str = "_expectation") -> str:
    return f"""
    from pathlib import Path
    from pytest_freeze import TestLocalAssetStorage, S3FreezeContext, register_context

    def pytest_freeze_configure() -> None:
        register_context(
            "s3",
            S3FreezeContext,
            storage=TestLocalAssetStorage(subdir="{asset_subdir}"),
            s3_path="{str(s3_path)}",
        )
    """


# --------------------------------------- TESTS -------------------------------------- #


def test_test_case_lifecycle(
    pytester: Pytester, tmp_path: Path, s3_tmp_path: UPath
) -> None:
    pytester.makeconftest(conftest(tmp_path, s3_tmp_path))
    pytester.makepyfile("""
    from pytest_freeze import FreezeAssertion

    def test_str(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("hello")
    """)

    # Act & Assert
    # 1) Check that the tmp_path is empty
    assert not list(tmp_path.iterdir())

    # 2) Run pytest and fail (creates .json.new pointer file)
    result = pytester.runpytest("--tb=line")
    result.assert_outcomes(failed=1)
    result.stdout.re_match_lines([r".*No freeze assets found\. Created `.new` file.*"])
    new_pointer_file = (
        tmp_path / "pointer" / "test_test_case_lifecycle.py--test_str.json.new"
    )
    assert new_pointer_file.exists()

    # 3) Update the fixture and check that relevant files exist
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1)
    pointer_file = tmp_path / "pointer" / "test_test_case_lifecycle.py--test_str.json"
    assert pointer_file.exists()
    pointer = AssetPointer.read(pointer_file)
    assert pointer.freeze_path.exists()

    # 4) Check that the new pytest run succeeds
    result = pytester.runpytest()
    result.assert_outcomes(passed=1)

    # 5) Check that a new freeze update does not modify the file
    mtime = os.path.getmtime(pointer_file)
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1)
    assert os.path.getmtime(pointer_file) == mtime

    # 6) Check that a subsequent change to the test fails the test again
    pytester.makepyfile("""
    from pytest_freeze import FreezeAssertion

    def test_str(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("hello-update")
    """)
    result = pytester.runpytest()
    result.assert_outcomes(failed=1)

    # 7) Check that a new freeze re-creates the pointer, pointing to a new file
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1)
    assert pointer_file.exists()
    assert os.path.getmtime(pointer_file) > mtime
    new_pointer = AssetPointer.read(pointer_file)
    assert new_pointer.freeze_path != pointer.freeze_path

    # 8) Check that the freeze test passes again
    result = pytester.runpytest()
    result.assert_outcomes(passed=1)


def test_stale_asset_deleted(
    pytester: Pytester, tmp_path: Path, s3_tmp_path: UPath
) -> None:
    # Arrange
    pytester.makeconftest(conftest(tmp_path, s3_tmp_path))
    pytester.makepyfile(TWO_KEYS_TEST)
    pytester.runpytest("--freeze-update")
    pointer_key2 = (
        tmp_path / "pointer" / "test_stale_asset_deleted.py--test_freeze--key2.json"
    )
    freeze_path = AssetPointer.read(pointer_key2).freeze_path
    pytester.makepyfile(ONE_KEY_TEST)

    # Act
    result = pytester.runpytest("--freeze-update")

    # Assert
    result.assert_outcomes(passed=1)
    assert not pointer_key2.exists()
    assert freeze_path.exists()


def test_delete_freeze_path(tmp_path: Path, s3_tmp_path: UPath) -> None:
    # Arrange
    from pytest_freeze import CentralAssetStorage

    context = S3FreezeContext(
        "test", storage=CentralAssetStorage(path=tmp_path), s3_path=s3_tmp_path
    )
    freeze_path = context.create_freeze_path()
    # Create an actual file on S3 so the path exists
    test_file = freeze_path / "test.txt"
    test_file.write_text("test content")
    assert freeze_path.exists()

    # Act
    context.delete_freeze_path(freeze_path)

    # Assert
    assert not freeze_path.exists()


def test_storage_options_used_for_stored_assets(
    tmp_path: Path, s3_server: str, s3_bucket: UPath
) -> None:
    # Arrange: configure the endpoint only through the storage options, not the environment
    from pytest_freeze import CentralAssetStorage

    s3_path = UPath(str(s3_bucket / str(uuid.uuid4())), endpoint_url=s3_server)
    context = S3FreezeContext(
        "test", storage=CentralAssetStorage(path=tmp_path), s3_path=s3_path
    )
    freeze_path = context.create_freeze_path()
    (freeze_path / "value.txt").write_text("hello")
    context.update_freeze_path("test_id", freeze_path)

    # Act
    stored_path = context.expected_freeze_path("test_id")

    # Assert
    assert (stored_path / "value.txt").read_text() == "hello"


def test_store_test_local_basic(
    pytester: Pytester, tmp_path: Path, s3_tmp_path: UPath
) -> None:
    # Arrange
    pytester.makeconftest(conftest_test_local(s3_tmp_path))
    subdir = pytester.mkdir("subdir")
    test_file = subdir / "test_example.py"
    test_file.write_text("""
from pytest_freeze import FreezeAssertion

def test_freeze(assert_freeze: FreezeAssertion) -> None:
    assert_freeze("value")
""")

    # Act
    result = pytester.runpytest("--freeze-update")

    # Assert
    result.assert_outcomes(passed=1)
    # Pointer file should be next to the test file
    pointer_file = subdir / "_expectation" / "subdir.test_example.py--test_freeze.json"
    assert pointer_file.exists()


def test_store_test_local_custom_subdir(
    pytester: Pytester, tmp_path: Path, s3_tmp_path: UPath
) -> None:
    # Arrange
    pytester.makeconftest(conftest_test_local(s3_tmp_path, asset_subdir="__pointers__"))
    subdir = pytester.mkdir("tests")
    test_file = subdir / "test_custom.py"
    test_file.write_text("""
from pytest_freeze import FreezeAssertion

def test_freeze(assert_freeze: FreezeAssertion) -> None:
    assert_freeze("value")
""")

    # Act
    result = pytester.runpytest("--freeze-update")

    # Assert
    result.assert_outcomes(passed=1)
    pointer_file = subdir / "__pointers__" / "tests.test_custom.py--test_freeze.json"
    assert pointer_file.exists()
    # Default _expectation should not exist
    assert not (subdir / "_expectation").exists()


def test_store_test_local_lifecycle(
    pytester: Pytester, tmp_path: Path, s3_tmp_path: UPath
) -> None:
    # Arrange
    pytester.makeconftest(conftest_test_local(s3_tmp_path))
    subdir = pytester.mkdir("subdir")
    test_file = subdir / "test_lifecycle.py"
    test_file.write_text("""
from pytest_freeze import FreezeAssertion

def test_freeze(assert_freeze: FreezeAssertion) -> None:
    assert_freeze("initial_value")
""")

    # 1) Update should create the pointer file
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1)
    pointer_file = (
        subdir / "_expectation" / "subdir.test_lifecycle.py--test_freeze.json"
    )
    assert pointer_file.exists()
    pointer = AssetPointer.read(pointer_file)
    # Verify the S3 freeze path exists and contains data
    assert pointer.freeze_path.exists()
    assert (pointer.freeze_path / "value.txt").exists()

    # 2) Subsequent run should pass (reads from S3)
    result = pytester.runpytest()
    result.assert_outcomes(passed=1)

    # 3) Verify the pointer file contains valid S3 path
    assert "s3://" in str(pointer.freeze_path)
