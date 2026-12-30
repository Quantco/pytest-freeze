# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

import os
from pathlib import Path

import pytest
from pytest import Pytester
from upath import UPath

from pytest_freeze import CentralAssetStorage
from pytest_freeze._context._base import AssetPointer
from pytest_freeze._context.local import LocalFreezeContext
from pytest_freeze._testing import ONE_KEY_TEST, TWO_KEYS_TEST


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


def conftest_test_local(local_path: Path, asset_subdir: str = "_expectation") -> str:
    return f"""
    from pathlib import Path
    from pytest_freeze import TestLocalAssetStorage, LocalFreezeContext, register_context

    def pytest_freeze_configure() -> None:
        register_context(
            "local",
            LocalFreezeContext,
            storage=TestLocalAssetStorage(subdir="{asset_subdir}"),
            local_path=Path({str(local_path)!r}),
        )
    """


# ------------------------------------------------------------------------------------ #


def test_test_case_lifecycle(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange
    pytester.makeconftest(conftest(tmp_path))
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


def test_custom_pointer_metadata(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange
    pytester.makeconftest(conftest(tmp_path))
    pytester.makepyfile("""
    from pytest_freeze import FreezeAssertion

    def test_str(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("hello", metadata={"model_version": "v3", "dataset": "prod"})
    """)

    # Act: write the new candidate pointer (test fails since no assets exist yet)
    result = pytester.runpytest("--tb=line")
    result.assert_outcomes(failed=1)

    # Assert: the .new pointer carries the custom metadata (Git metadata is not asserted here: the pytester runs outside any git repo.)
    new_pointer_file = (
        tmp_path / "pointer" / "test_custom_pointer_metadata.py--test_str.json.new"
    )
    pointer_new = AssetPointer.read(new_pointer_file)
    assert pointer_new.metadata["model_version"] == "v3"
    assert pointer_new.metadata["dataset"] == "prod"

    # Act: Properly generate freeze assets
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1)

    # Assert: the proper pointer carries the custom metadata
    pointer_file = (
        tmp_path / "pointer" / "test_custom_pointer_metadata.py--test_str.json"
    )
    pointer = AssetPointer.read(pointer_file)
    assert pointer.metadata["model_version"] == "v3"
    assert pointer.metadata["dataset"] == "prod"


def test_stale_asset_deleted(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange
    pytester.makeconftest(conftest(tmp_path))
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


def test_delete_freeze_path(tmp_path: Path) -> None:
    # Arrange
    from pytest_freeze import CentralAssetStorage

    context = LocalFreezeContext(
        "test",
        storage=CentralAssetStorage(path=tmp_path),
        local_path=Path(str(tmp_path / "data")),
    )
    freeze_path = context.create_freeze_path()
    # Create an actual file on local path so the path exists
    test_file = freeze_path / "test.txt"
    test_file.write_text("test content")
    assert freeze_path.exists()

    # Act
    context.delete_freeze_path(freeze_path)

    # Assert
    assert not freeze_path.exists()


@pytest.fixture
def committed_context(
    tmp_path: Path,
) -> tuple[LocalFreezeContext, UPath]:
    """A context with a committed pointer for `test_a`, plus its committed path."""
    context = LocalFreezeContext(
        "test",
        storage=CentralAssetStorage(path=tmp_path / "pointer"),
        local_path=tmp_path / "data",
    )
    committed_path = context.create_freeze_path()
    context.update_freeze_path("test_a", committed_path)
    return context, committed_path


def test_freeze_path_always_resolves_committed(
    committed_context: tuple[LocalFreezeContext, UPath],
) -> None:
    """`freeze_path` resolves the committed pointer even when a candidate exists."""
    # Arrange
    context, committed_path = committed_context
    context.write_new_freeze_path("test_a", context.create_freeze_path())

    # Act & Assert
    assert context.freeze_path("test_a") == committed_path


def test_freeze_path_on_other_file_system_raises(
    committed_context: tuple[LocalFreezeContext, UPath],
) -> None:
    """Pointers to another file system than the assets root cannot be read."""
    # Arrange
    context, _ = committed_context
    context.update_freeze_path("test_a", UPath("memory://other/asset"))

    # Act & Assert
    with pytest.raises(ValueError, match="not on the file system of the assets root"):
        context.freeze_path("test_a")


@pytest.mark.parametrize("prefer_new", [True, False])
def test_resolve_asset_path_no_candidate(
    committed_context: tuple[LocalFreezeContext, UPath], prefer_new: bool
) -> None:
    """Without a candidate pointer, both modes resolve into the committed dir."""
    # Arrange
    context, committed_path = committed_context

    # Act
    resolved = context.resolve_asset_path(
        "test_a", None, asset_name="value.txt", prefer_new=prefer_new
    )

    # Assert
    assert resolved == committed_path / "value.txt"


def test_resolve_asset_path_prefer_new_uses_candidate(
    committed_context: tuple[LocalFreezeContext, UPath],
) -> None:
    """`prefer_new=True` resolves into the `.json.new` candidate dir."""
    # Arrange
    context, _ = committed_context
    new_path = context.create_freeze_path()
    context.write_new_freeze_path("test_a", new_path)

    # Act
    resolved = context.resolve_asset_path(
        "test_a", None, asset_name="value.txt", prefer_new=True
    )

    # Assert
    assert resolved == new_path / "value.txt"


def test_resolve_asset_path_ignores_candidate_by_default(
    committed_context: tuple[LocalFreezeContext, UPath],
) -> None:
    """`prefer_new=False` stays on the committed dir even with a candidate present."""
    # Arrange
    context, committed_path = committed_context
    context.write_new_freeze_path("test_a", context.create_freeze_path())

    # Act
    resolved = context.resolve_asset_path(
        "test_a", None, asset_name="value.txt", prefer_new=False
    )

    # Assert
    assert resolved == committed_path / "value.txt"


def test_store_test_local_basic(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange - create test in a subdirectory
    pytester.makeconftest(conftest_test_local(tmp_path / "data"))
    subdir = pytester.path / "subdir"
    subdir.mkdir()
    test_file = subdir / "test_example.py"
    test_file.write_text("""
from pytest_freeze import FreezeAssertion

def test_str(assert_freeze: FreezeAssertion) -> None:
    assert_freeze("hello")
""")

    # Act - run pytest --freeze-update
    result = pytester.runpytest("--freeze-update", str(test_file))

    # Assert
    result.assert_outcomes(passed=1)
    pointer_file = subdir / "_expectation" / "subdir.test_example.py--test_str.json"
    assert pointer_file.exists()
    pointer = AssetPointer.read(pointer_file)
    assert pointer.freeze_path.exists()
    assert (pointer.freeze_path / "value.txt").read_text() == "hello"


def test_store_test_local_custom_subdir(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange
    pytester.makeconftest(
        conftest_test_local(tmp_path / "data", asset_subdir="__snapshots__")
    )
    subdir = pytester.path / "subdir"
    subdir.mkdir()
    test_file = subdir / "test_example.py"
    test_file.write_text("""
from pytest_freeze import FreezeAssertion

def test_str(assert_freeze: FreezeAssertion) -> None:
    assert_freeze("hello")
""")

    # Act
    result = pytester.runpytest("--freeze-update", str(test_file))

    # Assert
    result.assert_outcomes(passed=1)
    # Pointer should be in subdir/__snapshots__/
    pointer_file = subdir / "__snapshots__" / "subdir.test_example.py--test_str.json"
    assert pointer_file.exists()


def test_store_test_local_lifecycle(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange
    pytester.makeconftest(conftest_test_local(tmp_path / "data"))
    subdir = pytester.path / "subdir"
    subdir.mkdir()
    test_file = subdir / "test_example.py"
    test_file.write_text("""
from pytest_freeze import FreezeAssertion

def test_str(assert_freeze: FreezeAssertion) -> None:
    assert_freeze("hello")
""")

    # Act 1 - Create assets
    result = pytester.runpytest("--freeze-update", str(test_file))
    result.assert_outcomes(passed=1)

    pointer_file = subdir / "_expectation" / "subdir.test_example.py--test_str.json"
    assert pointer_file.exists()
    pointer = AssetPointer.read(pointer_file)
    original_freeze_path = pointer.freeze_path

    # Act 2 - Read assets (test should pass)
    result = pytester.runpytest(str(test_file))
    result.assert_outcomes(passed=1)

    # Act 3 - Modify test and verify failure
    test_file.write_text("""
from pytest_freeze import FreezeAssertion

def test_str(assert_freeze: FreezeAssertion) -> None:
    assert_freeze("hello-updated")
""")
    result = pytester.runpytest(str(test_file))
    result.assert_outcomes(failed=1)

    # Act 4 - Update assets
    result = pytester.runpytest("--freeze-update", str(test_file))
    result.assert_outcomes(passed=1)
    new_pointer = AssetPointer.read(pointer_file)
    assert new_pointer.freeze_path != original_freeze_path
    assert (new_pointer.freeze_path / "value.txt").read_text() == "hello-updated"

    # Act 5 - Test should pass again
    result = pytester.runpytest(str(test_file))
    result.assert_outcomes(passed=1)
