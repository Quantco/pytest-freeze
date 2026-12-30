# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from pathlib import Path

from pytest import Pytester

from pytest_freeze._testing import (
    ONE_KEY_TEST,
    TWO_KEYS_TEST,
    in_repo_context_conftest,
    local_context_conftest,
)


def _find_asset_dir(tmp_path: Path, suffix: str) -> Path:
    """Find asset directory ending with the given suffix."""
    match = next((d for d in tmp_path.iterdir() if d.name.endswith(suffix)), None)
    assert match is not None, (
        f"Asset '{suffix}' not found in {list(tmp_path.iterdir())}"
    )
    return match


def test_stale_asset_fails_by_default(pytester: Pytester, tmp_path: Path) -> None:
    """Test that stale assets cause test failure by default."""
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile(TWO_KEYS_TEST)
    pytester.runpytest("--freeze-update")
    pytester.makepyfile(ONE_KEY_TEST)

    # Act
    result = pytester.runpytest("--freeze-no-write-new")

    # Assert
    result.assert_outcomes(passed=1, errors=1)
    result.stdout.re_match_lines([r".*Stale freeze assets found.*key2.*"])


def test_stale_asset_ignored_with_flag(pytester: Pytester, tmp_path: Path) -> None:
    """Test that --freeze-ignore-unused prevents stale asset failure."""
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile(TWO_KEYS_TEST)
    pytester.runpytest("--freeze-update")
    pytester.makepyfile(ONE_KEY_TEST)

    # Act
    result = pytester.runpytest("--freeze-no-write-new", "--freeze-ignore-unused")

    # Assert
    result.assert_outcomes(passed=1)


def test_stale_asset_deleted_with_flag(pytester: Pytester, tmp_path: Path) -> None:
    """Test that stale assets are deleted with --freeze-delete-unused."""
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile(TWO_KEYS_TEST)
    pytester.runpytest("--freeze-update")
    key2_dir = _find_asset_dir(tmp_path, "--key2")
    pytester.makepyfile(ONE_KEY_TEST)

    # Act
    result = pytester.runpytest("--freeze-no-write-new", "--freeze-delete-unused")

    # Assert
    result.assert_outcomes(passed=1)
    assert not key2_dir.exists()


def test_stale_default_asset(pytester: Pytester, tmp_path: Path) -> None:
    """Test detection of stale default asset (no asset_key)."""
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    from pytest_freeze import FreezeAssertion

    def test_freeze(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("value")
    """)
    pytester.runpytest("--freeze-update")
    default_dir = tmp_path / "test_stale_default_asset.py--test_freeze"
    assert default_dir.exists()
    pytester.makepyfile("""
    from pytest_freeze import FreezeAssertion

    def test_freeze(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("value", asset_key="new_key")
    """)

    # Act
    result = pytester.runpytest("--freeze-update")

    # Assert
    result.assert_outcomes(passed=1)
    assert not default_dir.exists()
    assert _find_asset_dir(tmp_path, "--new_key").exists()


def test_conflicting_unused_flags(pytester: Pytester, tmp_path: Path) -> None:
    """Test that --freeze-ignore-unused and --freeze-delete-unused are mutually
    exclusive."""
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))

    # Act
    result = pytester.runpytest("--freeze-ignore-unused", "--freeze-delete-unused")

    # Assert
    assert result.ret != 0
    result.stderr.re_match_lines([r".*mutually exclusive.*"])


def test_stale_check_runs_even_without_assertions(
    pytester: Pytester, tmp_path: Path
) -> None:
    """Test that stale check runs even when assert_freeze is not called.

    If a test requests the assert_freeze fixture but doesn't call it, existing assets
    for that test should still be detected as stale.
    """
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile(ONE_KEY_TEST)
    pytester.runpytest("--freeze-update")
    pytester.makepyfile("""
    from pytest_freeze import FreezeAssertion

    def test_freeze(assert_freeze: FreezeAssertion) -> None:
        pass  # Don't call assert_freeze
    """)

    # Act
    result = pytester.runpytest("--freeze-no-write-new")

    # Assert - existing assets should be detected as stale
    result.assert_outcomes(passed=1, errors=1)
    result.stdout.re_match_lines([r".*Stale freeze assets found.*key1.*"])


def test_new_only_asset_deleted_with_write_new(
    pytester: Pytester, tmp_path: Path
) -> None:
    """Test that stale .new-only assets are deleted when write_new is enabled."""
    # Arrange - run a test that writes a .new file (no real asset exists)
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile(ONE_KEY_TEST)
    result = pytester.runpytest()
    result.assert_outcomes(failed=1)
    key1_dir = _find_asset_dir(tmp_path, "--key1")
    assert key1_dir.exists()

    # Change the test so it no longer uses key1
    pytester.makepyfile("""
    from pytest_freeze import FreezeAssertion

    def test_freeze(assert_freeze: FreezeAssertion) -> None:
        pass
    """)

    # Act - default write_new=True
    result = pytester.runpytest()

    # Assert - stale .new-only asset is deleted and test passes
    result.assert_outcomes(passed=1)
    assert "Stale freeze assets" not in result.stdout.str()
    assert not key1_dir.exists()


def test_new_only_asset_not_reported_as_stale_without_write_new(
    pytester: Pytester, tmp_path: Path
) -> None:
    """Test that .new-only assets don't trigger stale detection when write_new=False."""
    # Arrange - run a test that writes a .new file (no real asset exists)
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile(ONE_KEY_TEST)
    result = pytester.runpytest()
    result.assert_outcomes(failed=1)

    # Change the test so it no longer uses key1
    pytester.makepyfile("""
    from pytest_freeze import FreezeAssertion

    def test_freeze(assert_freeze: FreezeAssertion) -> None:
        pass
    """)

    # Act
    result = pytester.runpytest("--freeze-no-write-new")

    # Assert - no stale error, but .new asset is not deleted either
    result.assert_outcomes(passed=1)
    assert "Stale freeze assets" not in result.stdout.str()


def test_failed_assertion_does_not_report_subsequent_assets_as_stale(
    pytester: Pytester, tmp_path: Path
) -> None:
    """Test that when an assertion fails, later assets are not reported as stale.

    Regression test: When a test has multiple assert_freeze calls and the first one
    fails, subsequent assets should NOT be reported as stale, since the test never
    reached those assertions.
    """
    # Arrange - create assets with two keys
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile(TWO_KEYS_TEST)
    pytester.runpytest("--freeze-update")

    # Modify the test so the first assertion will fail (wrong value)
    pytester.makepyfile("""
    from pytest_freeze import FreezeAssertion

    def test_freeze(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("WRONG_VALUE", asset_key="key1")  # This will fail
        assert_freeze("value2", asset_key="key2")  # This won't be reached
    """)

    # Act - run without --freeze-update, causing first assertion to fail
    result = pytester.runpytest()

    # Assert
    # We should only see the assertion failure, NOT a stale asset error
    result.assert_outcomes(failed=1, errors=0)
    assert "Stale freeze assets" not in result.stdout.str()
    # Further, .new asset should be written for key1
    key1_dir = _find_asset_dir(tmp_path, "--key1")
    assert (key1_dir / "key1.txt.new").exists()


def test_new_only_pointer_asset_deleted_with_write_new(
    pytester: Pytester, tmp_path: Path
) -> None:
    """Stale .json.new pointer files are deleted when write_new is enabled."""
    # Arrange – run ONE_KEY_TEST without an existing asset → creates .json.new
    pytester.makeconftest(local_context_conftest(tmp_path))
    pytester.makepyfile(ONE_KEY_TEST)
    result = pytester.runpytest()
    result.assert_outcomes(failed=1)
    json_new = (
        tmp_path
        / "pointer"
        / "test_new_only_pointer_asset_deleted_with_write_new.py--test_freeze--key1.json.new"
    )
    assert json_new.exists()

    # Change the test to no longer use key1
    pytester.makepyfile("""
    from pytest_freeze import FreezeAssertion

    def test_freeze(assert_freeze: FreezeAssertion) -> None:
        pass
    """)

    # Act – default write_new=True should clean up stale .json.new
    result = pytester.runpytest()

    # Assert
    result.assert_outcomes(passed=1)
    assert not json_new.exists()


def test_new_only_pointer_asset_not_reported_as_stale_without_write_new(
    pytester: Pytester, tmp_path: Path
) -> None:
    """Stale .json.new pointer files don't trigger stale detection when
    write_new=False."""
    # Arrange
    pytester.makeconftest(local_context_conftest(tmp_path))
    pytester.makepyfile(ONE_KEY_TEST)
    result = pytester.runpytest()
    result.assert_outcomes(failed=1)

    pytester.makepyfile("""
    from pytest_freeze import FreezeAssertion

    def test_freeze(assert_freeze: FreezeAssertion) -> None:
        pass
    """)

    # Act
    result = pytester.runpytest("--freeze-no-write-new")

    # Assert – no stale error, .json.new NOT deleted (cleanup disabled)
    result.assert_outcomes(passed=1)
    assert "Stale freeze assets" not in result.stdout.str()
