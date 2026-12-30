# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

import os
from pathlib import Path

import pytest
from pytest import Pytester
from typer.testing import CliRunner

from pytest_freeze import CentralAssetStorage
from pytest_freeze._context.in_repo import InRepoFreezeContext
from pytest_freeze._testing import (
    ONE_KEY_TEST,
    TWO_KEYS_TEST,
    in_repo_context_conftest,
    in_repo_context_conftest_test_local,
    in_repo_context_conftest_test_local_stem,
)
from pytest_freeze.cli import cli


def test_test_case_lifecycle(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    from pytest_freeze import FreezeAssertion

    def test_str(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("hello")
    """)

    # Act & Assert
    # 1) Check that the tmp_path is empty
    assert not list(tmp_path.iterdir())

    # 2) Run pytest and fail (creates .new file)
    result = pytester.runpytest("--tb=line")
    result.assert_outcomes(failed=1)
    result.stdout.re_match_lines([r".*No freeze assets found\. Created `.new` file.*"])
    new_file = tmp_path / "test_test_case_lifecycle.py--test_str" / "value.txt.new"
    assert new_file.exists()

    # 3) Update the fixture and check that file exists
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1)
    asset_file = tmp_path / "test_test_case_lifecycle.py--test_str" / "value.txt"
    assert asset_file.exists()

    # 4) Check that the new pytest run succeeds
    result = pytester.runpytest()
    result.assert_outcomes(passed=1)

    # 5) Check that a new freeze update does not modify the file
    mtime = os.path.getmtime(asset_file)
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1)
    assert os.path.getmtime(asset_file) == mtime

    # 6) Check that a subsequent change to the test fails the test again
    pytester.makepyfile("""
    from pytest_freeze import FreezeAssertion

    def test_str(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("hello-update")
    """)
    result = pytester.runpytest()
    result.assert_outcomes(failed=1)

    # 7) Check that a new freeze re-creates the file
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1)
    assert asset_file.exists()
    assert os.path.getmtime(asset_file) > mtime

    # 8) Check that the freeze test passes again
    result = pytester.runpytest()
    result.assert_outcomes(passed=1)


def test_expected_freeze_path(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile(f"""
    import pytest
    from pytest_freeze import FreezeAssertion, FreezeContext

    @pytest.mark.freeze(id="test")
    def test_str(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("hello")

    def test_ref(freeze_context: FreezeContext) -> None:
        assert (
            str(freeze_context.expected_freeze_path("test"))
            == {str(tmp_path / "test")!r}
        )
    """)

    # Act & Assert
    # 1) Check that no freeze assets exist yet (test_str fails, creates .new)
    #    Note: test_ref passes because write_new_freeze_path creates the directory
    result = pytester.runpytest("--tb=line")
    result.assert_outcomes(passed=1, failed=1)
    result.stdout.re_match_lines([r".*No freeze assets found\. Created `.new` file.*"])

    # 2) Check that updating works
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1, skipped=1)

    # 3) Check that the subsequent run passes
    result = pytester.runpytest()
    result.assert_outcomes(passed=2)


def test_expected_freeze_path_nonexistent_test_id(
    pytester: Pytester, tmp_path: Path
) -> None:
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    from pytest_freeze import FreezeContext

    def test_error(freeze_context: FreezeContext) -> None:
        freeze_context.expected_freeze_path("nonexistent_test_id")
    """)

    # Act
    result = pytester.runpytest("--tb=line")

    # Assert
    result.assert_outcomes(failed=1)
    result.stdout.re_match_lines([r".*RuntimeError.*not available.*"])


def test_stale_asset_deleted(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile(TWO_KEYS_TEST)
    pytester.runpytest("--freeze-update")
    key2_dir = tmp_path / "test_stale_asset_deleted.py--test_freeze--key2"
    pytester.makepyfile(ONE_KEY_TEST)

    # Act
    result = pytester.runpytest("--freeze-update")

    # Assert
    result.assert_outcomes(passed=1)
    assert not key2_dir.exists()


def test_list_new_only_asset_keys_nonexistent_dir(tmp_path: Path) -> None:
    # Arrange
    context = InRepoFreezeContext(
        "test",
        storage=CentralAssetStorage(path=tmp_path / "nonexistent"),
    )

    # Act & Assert
    assert context.list_new_only_asset_keys("some_test_id") == []


def test_delete_freeze_path(tmp_path: Path) -> None:
    # Arrange
    context = InRepoFreezeContext(
        "test",
        storage=CentralAssetStorage(path=tmp_path),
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


def test_store_test_local_basic(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange - create test in a subdirectory
    pytester.makeconftest(in_repo_context_conftest_test_local())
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
    # Asset should be in subdir/_expectation/ not in tmp_path
    asset_dir = subdir / "_expectation" / "subdir.test_example.py--test_str"
    assert asset_dir.exists()
    assert (asset_dir / "value.txt").exists()
    assert (asset_dir / "value.txt").read_text() == "hello"


def test_store_test_local_custom_subdir(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange - create test in a subdirectory with custom asset_subdir
    pytester.makeconftest(
        in_repo_context_conftest_test_local(asset_subdir="__snapshots__")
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
    # Asset should be in subdir/__snapshots__/
    asset_dir = subdir / "__snapshots__" / "subdir.test_example.py--test_str"
    assert asset_dir.exists()
    assert (asset_dir / "value.txt").exists()


def test_store_test_local_with_custom_id(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange - create test with custom ID
    pytester.makeconftest(in_repo_context_conftest_test_local())
    subdir = pytester.path / "subdir"
    subdir.mkdir()
    test_file = subdir / "test_example.py"
    test_file.write_text("""
import pytest
from pytest_freeze import FreezeAssertion

@pytest.mark.freeze(id="my_custom_id")
def test_str(assert_freeze: FreezeAssertion) -> None:
    assert_freeze("hello")
""")

    # Act
    result = pytester.runpytest("--freeze-update", str(test_file))

    # Assert
    result.assert_outcomes(passed=1)
    # Asset should still be in subdir/_expectation/ with the custom ID
    asset_dir = subdir / "_expectation" / "my_custom_id"
    assert asset_dir.exists()
    assert (asset_dir / "value.txt").exists()


def test_store_test_local_disabled_default(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange - use regular conftest (CentralAssetStorage)
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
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
    # Asset should be in tmp_path (central dir), not next to test
    asset_dir = tmp_path / "subdir.test_example.py--test_str"
    assert asset_dir.exists()
    # Make sure it's NOT in subdir/_expectation/
    assert not (subdir / "_expectation").exists()


def test_store_test_local_lifecycle(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange
    pytester.makeconftest(in_repo_context_conftest_test_local())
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

    asset_file = (
        subdir / "_expectation" / "subdir.test_example.py--test_str" / "value.txt"
    )
    assert asset_file.exists()
    assert asset_file.read_text() == "hello"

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
    assert asset_file.read_text() == "hello-updated"

    # Act 5 - Test should pass again
    result = pytester.runpytest(str(test_file))
    result.assert_outcomes(passed=1)


def test_test_local_cross_directory_asset_access(
    pytester: Pytester, tmp_path: Path
) -> None:
    """Test that assets from tests in other directories can be accessed.

    This tests the fallback path resolution when a test consumes assets from another
    test that is not part of the current pytest run.
    """
    # Arrange - set up test-local storage
    pytester.makeconftest(in_repo_context_conftest_test_local())

    # Create test in foo/ that generates an asset with custom ID
    foo_dir = pytester.path / "foo"
    foo_dir.mkdir()
    (foo_dir / "test_one.py").write_text("""
import pytest
from pytest_freeze import FreezeAssertion

@pytest.mark.freeze(id="shared_asset")
def test_generator(assert_freeze: FreezeAssertion) -> None:
    assert_freeze("generated_value")
""")

    # Create test in bar/ that reads the asset from foo/
    bar_dir = pytester.path / "bar"
    bar_dir.mkdir()
    (bar_dir / "test_two.py").write_text("""
import pytest
from pytest_freeze import FreezeAssertion, FreezeAssetRef, FreezeContext
from pytest_freeze.comparators.string import StringComparator

@pytest.mark.freeze(uses=["shared_asset"])
def test_consumer(assert_freeze: FreezeAssertion, freeze_context: FreezeContext) -> None:
    # Load the asset from the other test
    ref = FreezeAssetRef(freeze_context=freeze_context, test_id="shared_asset")
    content = StringComparator.load_asset(ref, prefer_new=False)
    assert content == "generated_value"
    assert_freeze(f"consumed: {content}")
""")

    # Act 1 - Run both tests to create assets
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=2)

    # Verify assets were created in the correct locations
    foo_asset = foo_dir / "_expectation" / "shared_asset" / "value.txt"
    bar_asset = (
        bar_dir / "_expectation" / "bar.test_two.py--test_consumer" / "value.txt"
    )
    assert foo_asset.exists()
    assert foo_asset.read_text() == "generated_value"
    assert bar_asset.exists()
    assert bar_asset.read_text() == "consumed: generated_value"

    # Act 2 - Run ONLY the bar/ tests (foo/ test is not in current run)
    # This should still work because the fallback path resolution should find
    # the asset in foo/_expectation/.
    result = pytester.runpytest(str(bar_dir))
    result.assert_outcomes(passed=1)


def test_two_assets_ini_write_new_false_with_cli_update(
    pytester: Pytester, tmp_path: Path
) -> None:
    """Test workflow with freeze_write_new=false INI option and two assets.

    1. Generate assets using --freeze-update, assert everything passes
    2. Change both assets. Rerun test, assert that it fails (no .new files created)
    3. Rerun test with --freeze-write-new, assert that it fails (.new files created)
    4. Run freeze-update CLI
    5. Rerun test, assert that it passes
    """
    runner = CliRunner()

    # Arrange - set up in-repo context with freeze_write_new=false
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makeini(
        """
        [pytest]
        freeze_write_new = false
        """
    )
    pytester.makepyfile(
        """
        from pytest_freeze import FreezeAssertion

        def test_freeze(assert_freeze: FreezeAssertion) -> None:
            assert_freeze("value1", asset_key="key1")
            assert_freeze("value2", asset_key="key2")
        """
    )

    asset_dir_key1 = (
        tmp_path
        / "test_two_assets_ini_write_new_false_with_cli_update.py--test_freeze--key1"
    )
    asset_dir_key2 = (
        tmp_path
        / "test_two_assets_ini_write_new_false_with_cli_update.py--test_freeze--key2"
    )

    # Step 1: Generate assets using --freeze-update
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1)
    assert (asset_dir_key1 / "key1.txt").read_text() == "value1"
    assert (asset_dir_key2 / "key2.txt").read_text() == "value2"

    # Step 2: Change both assets and rerun - should fail, no .new files
    pytester.makepyfile(
        """
        from pytest_freeze import FreezeAssertion

        def test_freeze(assert_freeze: FreezeAssertion) -> None:
            assert_freeze("value1-changed", asset_key="key1")
            assert_freeze("value2-changed", asset_key="key2")
        """
    )
    result = pytester.runpytest()
    result.assert_outcomes(failed=1)
    # No .new files should be created because freeze_write_new=false
    assert not (asset_dir_key1 / "key1.txt.new").exists()
    assert not (asset_dir_key2 / "key2.txt.new").exists()
    # Original assets should be unchanged
    assert (asset_dir_key1 / "key1.txt").read_text() == "value1"
    assert (asset_dir_key2 / "key2.txt").read_text() == "value2"

    # Step 3: Rerun with --freeze-write-new - should fail but create .new files
    result = pytester.runpytest("--freeze-write-new")
    result.assert_outcomes(failed=1)
    # .new files should now be created
    assert (asset_dir_key1 / "key1.txt.new").read_text() == "value1-changed"
    assert (asset_dir_key2 / "key2.txt.new").read_text() == "value2-changed"
    # Original assets should still be unchanged
    assert (asset_dir_key1 / "key1.txt").read_text() == "value1"
    assert (asset_dir_key2 / "key2.txt").read_text() == "value2"

    # Step 4: Run freeze-update CLI
    cli_result = runner.invoke(cli, ["update", str(tmp_path)])
    assert cli_result.exit_code == 0

    # Verify CLI updated the assets
    assert (asset_dir_key1 / "key1.txt").read_text() == "value1-changed"
    assert (asset_dir_key2 / "key2.txt").read_text() == "value2-changed"
    assert not (asset_dir_key1 / "key1.txt.new").exists()
    assert not (asset_dir_key2 / "key2.txt.new").exists()

    # Step 5: Rerun test - should pass
    result = pytester.runpytest()
    result.assert_outcomes(passed=1)


def test_two_nonexistent_assets_both_create_new_files(
    pytester: Pytester, tmp_path: Path
) -> None:
    """When no assets exist and a test has two assert_freeze calls, both .new files
    should be created (not just the first one)."""
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile(
        """
        from pytest_freeze import FreezeAssertion

        def test_freeze(assert_freeze: FreezeAssertion) -> None:
            assert_freeze("value1", asset_key="key1")
            assert_freeze("value2", asset_key="key2")
        """
    )

    asset_dir_key1 = (
        tmp_path
        / "test_two_nonexistent_assets_both_create_new_files.py--test_freeze--key1"
    )
    asset_dir_key2 = (
        tmp_path
        / "test_two_nonexistent_assets_both_create_new_files.py--test_freeze--key2"
    )

    # Act - run without any existing assets
    result = pytester.runpytest()

    # Assert - test should fail, but both .new files should be created
    result.assert_outcomes(failed=1)
    assert (asset_dir_key1 / "key1.txt.new").exists()
    assert (asset_dir_key2 / "key2.txt.new").exists()


@pytest.mark.parametrize(
    "tests_dir_name",
    [
        pytest.param(None, id="conftest-in-rootdir"),
        pytest.param("tests", id="conftest-below-rootdir"),
    ],
)
def test_test_local_cross_directory_uses_reconstruction_not_scan(
    pytester: Pytester, tests_dir_name: str | None
) -> None:
    """Test that path reconstruction (tier 2) is used for standard test IDs.

    When using default test IDs (not custom), the path can be reconstructed from the
    test ID, which is relative to the rootdir, without needing to scan the filesystem.
    The asset is duplicated in the scan root, so reaching the scanning fallback (tier 3)
    fails as ambiguous.
    """
    # Arrange
    tests_dir = (
        pytester.path if tests_dir_name is None else pytester.mkdir(tests_dir_name)
    )
    id_prefix = "" if tests_dir_name is None else f"{tests_dir_name}."
    (tests_dir / "conftest.py").write_text("""
from pytest_freeze import TestLocalAssetStorage, InRepoFreezeContext, register_context

def pytest_freeze_configure() -> None:
    register_context(
        "in-repo",
        InRepoFreezeContext,
        storage=TestLocalAssetStorage(subdir="_expectation"),
    )
""")

    # Create test in foo/ that generates an asset (NO custom ID - uses default)
    foo_dir = tests_dir / "foo"
    foo_dir.mkdir()
    (foo_dir / "test_one.py").write_text("""
import pytest
from pytest_freeze import FreezeAssertion

def test_generator(assert_freeze: FreezeAssertion) -> None:
    assert_freeze("generated_value")
""")

    # Create test in bar/ that reads the asset using the default test ID
    bar_dir = tests_dir / "bar"
    bar_dir.mkdir()
    test_id = f"{id_prefix}foo.test_one.py--test_generator"
    (bar_dir / "test_two.py").write_text(f"""
import pytest
from pytest_freeze import FreezeAssertion, FreezeAssetRef, FreezeContext
from pytest_freeze.comparators.string import StringComparator

@pytest.mark.freeze(uses=["{test_id}"])
def test_consumer(assert_freeze: FreezeAssertion, freeze_context: FreezeContext) -> None:
    # Load the asset from the other test using its default test ID
    ref = FreezeAssetRef(freeze_context=freeze_context, test_id="{test_id}")
    content = StringComparator.load_asset(ref, prefer_new=False)
    assert content == "generated_value"
    assert_freeze(f"consumed: {{content}}")
""")

    # Act 1 - Run both tests to create assets
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=2)

    # Verify assets were created with the default test ID format
    foo_asset = foo_dir / "_expectation" / test_id / "value.txt"
    assert foo_asset.exists()
    assert foo_asset.read_text() == "generated_value"
    (tests_dir / "dup" / "_expectation" / test_id).mkdir(parents=True)

    # Act 2 - Run ONLY the bar/ tests
    # The path reconstruction should find foo/test_one.py from the test ID
    result = pytester.runpytest(str(bar_dir))
    result.assert_outcomes(passed=1)


def test_test_local_without_conftest_scans_testpaths(pytester: Pytester) -> None:
    """Test a multi-package layout: no conftest.py above all packages' tests."""
    # Arrange - the storage is registered by a plugin, scan roots are the testpaths
    pytester.syspathinsert()
    pytester.makepyfile(
        storage_plugin="""
from pytest_freeze import TestLocalAssetStorage, InRepoFreezeContext, register_context

def pytest_freeze_configure() -> None:
    register_context("in-repo", InRepoFreezeContext, storage=TestLocalAssetStorage())
"""
    )
    pytester.makeini(
        "[pytest]\naddopts = -p storage_plugin\ntestpaths = pkg_a/test_*.py pkg_b\n"
    )
    # The asset belongs to a test in pkg_a, which is not collected below
    pytester.makepyfile(**{"pkg_a/test_generate": ""})
    asset_dir = pytester.path / "pkg_a" / "_expectation" / "shared_asset"
    asset_dir.mkdir(parents=True)
    (asset_dir / "value.txt").write_text("generated_value")
    pytester.makepyfile(
        **{
            "pkg_b/test_consume": """
                import pytest
                from pytest_freeze import FreezeAssetRef, FreezeContext
                from pytest_freeze.comparators.string import StringComparator

                @pytest.mark.freeze(uses=["shared_asset"])
                def test_consumer(freeze_context: FreezeContext) -> None:
                    ref = FreezeAssetRef(freeze_context=freeze_context, test_id="shared_asset")
                    assert StringComparator.load_asset(ref, prefer_new=False) == "generated_value"
            """
        }
    )

    # Act
    result = pytester.runpytest("pkg_b")

    # Assert
    result.assert_outcomes(passed=1)


def test_store_test_local_stem_test_id(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange
    pytester.makeconftest(in_repo_context_conftest_test_local_stem())
    subdir = pytester.path / "subdir"
    subdir.mkdir()
    test_file = subdir / "test_example.py"
    test_file.write_text("""
from pytest_freeze import FreezeAssertion

def test_multi(assert_freeze: FreezeAssertion) -> None:
    assert_freeze("value1", asset_key="key1")
    assert_freeze("value2", asset_key="key2")
""")

    # Act
    result = pytester.runpytest("--freeze-update", str(test_file))

    # Assert - asset paths use stem ("test_example") instead of full path
    result.assert_outcomes(passed=1)
    expectation_dir = subdir / "_expectation"
    assert (expectation_dir / "test_example--test_multi--key1" / "key1.txt").exists()
    assert (expectation_dir / "test_example--test_multi--key2" / "key2.txt").exists()

    # Verify reading back works
    result = pytester.runpytest(str(test_file))
    result.assert_outcomes(passed=1)


@pytest.fixture
def committed_context(tmp_path: Path) -> InRepoFreezeContext:
    """A context with a committed `value.txt` asset for `test_a`."""
    context = InRepoFreezeContext("test", storage=CentralAssetStorage(path=tmp_path))
    src = context.create_freeze_path()
    (src / "value.txt").write_text("committed")
    context.update_freeze_path("test_a", src)
    return context


@pytest.mark.parametrize("prefer_new", [True, False])
def test_resolve_asset_path_no_new_sibling(
    committed_context: InRepoFreezeContext, prefer_new: bool
) -> None:
    """Without a `.new` sibling, both modes resolve to the committed asset."""
    # Arrange
    committed = committed_context.expected_freeze_path("test_a") / "value.txt"

    # Act
    resolved = committed_context.resolve_asset_path(
        "test_a", None, asset_name="value.txt", prefer_new=prefer_new
    )

    # Assert
    assert resolved == committed


def test_resolve_asset_path_prefer_new_picks_sibling(
    committed_context: InRepoFreezeContext,
) -> None:
    """With a `.new` sibling, `prefer_new=True` resolves to it."""
    # Arrange
    new_path = committed_context.expected_freeze_path("test_a") / "value.txt.new"
    new_path.write_text("candidate")

    # Act
    resolved = committed_context.resolve_asset_path(
        "test_a", None, asset_name="value.txt", prefer_new=True
    )

    # Assert
    assert resolved == new_path


def test_resolve_asset_path_ignores_sibling_by_default(
    committed_context: InRepoFreezeContext,
) -> None:
    """With a `.new` sibling, `prefer_new=False` still resolves to the committed
    asset."""
    # Arrange
    freeze_dir = committed_context.expected_freeze_path("test_a")
    (freeze_dir / "value.txt.new").write_text("candidate")

    # Act
    resolved = committed_context.resolve_asset_path(
        "test_a", None, asset_name="value.txt", prefer_new=False
    )

    # Assert
    assert resolved == freeze_dir / "value.txt"


def test_context_scoped_shared_id_test_local_storage(pytester: Pytester) -> None:
    """TestLocalAssetStorage resolves shared freeze IDs to the active context's test
    file directory rather than an inactive context's test file collected later."""
    pytester.makeconftest("""
    from pytest_freeze import InRepoFreezeContext, TestLocalAssetStorage, register_context

    def pytest_freeze_configure() -> None:
        register_context(
            "ctx-a",
            InRepoFreezeContext,
            storage=TestLocalAssetStorage(subdir="_expectation_a"),
        )
        register_context(
            "ctx-b",
            InRepoFreezeContext,
            storage=TestLocalAssetStorage(subdir="_expectation_b"),
        )
    """)

    dir_a = pytester.path / "dir_a"
    dir_a.mkdir()
    (dir_a / "test_prod_a.py").write_text("""
import pytest
from pytest_freeze import FreezeAssertion

@pytest.mark.freeze(id="shared", context="ctx-a")
def test_producer_a(assert_freeze: FreezeAssertion) -> None:
    assert_freeze("value-a")
""")

    dir_b = pytester.path / "dir_b"
    dir_b.mkdir()
    (dir_b / "test_prod_b.py").write_text("""
import pytest
from pytest_freeze import FreezeAssertion

@pytest.mark.freeze(id="shared", context="ctx-b")
def test_producer_b(assert_freeze: FreezeAssertion) -> None:
    assert_freeze("value-b")
""")

    dir_c = pytester.path / "dir_c"
    dir_c.mkdir()
    (dir_c / "test_consumer.py").write_text("""
import pytest
from pytest_freeze import FreezeAssertion, FreezeAssetRef, use_freeze_asset
from pytest_freeze.comparators.string import StringComparator

@pytest.fixture
@use_freeze_asset(id="shared")
def shared_asset(asset_pointer: FreezeAssetRef) -> str:
    return StringComparator.load_asset(asset_pointer, prefer_new=False)

@pytest.mark.freeze(context="ctx-a")
def test_consumer(assert_freeze: FreezeAssertion, shared_asset: str) -> None:
    assert_freeze(f"consumed:{shared_asset}")
""")

    result_a = pytester.runpytest("--freeze-update", "--freeze-context", "ctx-a")
    result_a.assert_outcomes(passed=2, skipped=1)
    assert (dir_a / "_expectation_a" / "shared" / "value.txt").read_text() == "value-a"
    assert not (dir_b / "_expectation_a").exists()
    assert (
        dir_c / "_expectation_a" / "dir_c.test_consumer.py--test_consumer" / "value.txt"
    ).read_text() == "consumed:value-a"

    result_b = pytester.runpytest("--freeze-update", "--freeze-context", "ctx-b")
    result_b.assert_outcomes(passed=1, skipped=2)
    assert (dir_b / "_expectation_b" / "shared" / "value.txt").read_text() == "value-b"
    assert not (dir_a / "_expectation_b").exists()
