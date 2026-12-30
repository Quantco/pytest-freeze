# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from pathlib import Path

from pytest import Pytester

from pytest_freeze._testing import in_repo_context_conftest


def test_context_selection(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange
    pytester.makeconftest(f"""
    from pathlib import Path
    from pytest_freeze import CentralAssetStorage, InRepoFreezeContext, LocalFreezeContext, register_context

    def pytest_freeze_configure() -> None:
        register_context(
            "in-repo",
            InRepoFreezeContext,
            storage=CentralAssetStorage(path=Path({str(tmp_path / "in-repo")!r})),
        )
        register_context(
            "local",
            LocalFreezeContext,
            storage=CentralAssetStorage(path=Path({str(tmp_path / "local-pointer")!r})),
            local_path=Path({str(tmp_path / "local-data")!r}),
        )
    """)
    pytester.makepyfile("""
    import pytest
    from pytest_freeze import FreezeAssertion

    def test_default_context(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("test1")

    @pytest.mark.freeze(context="in-repo")
    def test_in_repo_context(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("test2")

    @pytest.mark.freeze(context="local")
    def test_local_context(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("test3")

    @pytest.mark.freeze(context=["in-repo", "local"])
    def test_all_contexts(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("test4")

    def test_non_freeze() -> None:
        assert True
    """)

    # Act & Assert
    # 1) Run the default context
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=3, skipped=2)

    # 2) Run the in-repo context (same as 1)
    result = pytester.runpytest("--freeze-update", "--freeze-context", "in-repo")
    result.assert_outcomes(passed=3, skipped=2)

    # 3) Run the local context
    result = pytester.runpytest("--freeze-update", "--freeze-context", "local")
    result.assert_outcomes(passed=2, skipped=3)

    # 4) Run tests in the default context (includes non-freeze test)
    result = pytester.runpytest()
    result.assert_outcomes(passed=4, skipped=1)

    # 5) Run tests in the local context (does not include non-freeze test)
    result = pytester.runpytest("--freeze-context", "local")
    result.assert_outcomes(passed=2, skipped=3)


def test_freeze_only(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    from pytest_freeze import FreezeAssertion

    def test_no_freeze() -> None:
        assert True

    def test_freeze(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("test")
    """)

    # Act & Assert
    # 1) Updating should only run the freeze test
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1, skipped=1)

    # 2) Executing should run both tests
    result = pytester.runpytest()
    result.assert_outcomes(passed=2)

    # 3) Using `--freeze-only` should again only run the freeze test
    result = pytester.runpytest("--freeze-only")
    result.assert_outcomes(passed=1, skipped=1)


def test_nonexistent_context(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    from pytest_freeze import FreezeAssertion

    def test_freeze(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("test")
    """)

    # Act
    result = pytester.runpytest("--freeze-context", "nonexistent", "--tb=line")

    # Assert
    result.stdout.re_match_lines([r".*Context 'nonexistent' is not registered.*"])


def test_write_new_with_update_errors(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    from pytest_freeze import FreezeAssertion

    def test_freeze(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("test")
    """)

    # Act
    result = pytester.runpytest("--freeze-update", "--freeze-write-new", "--tb=line")

    # Assert
    assert result.ret != 0
    result.stderr.re_match_lines([r"ERROR: Unsupported option combination"])


def test_missing_assets_normal_mode(pytester: Pytester, tmp_path: Path) -> None:
    """Test running with --freeze-no-write-new and without --freeze-update when no
    assets exist to ensure the error message in normal mode is shown."""
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    from pytest_freeze import FreezeAssertion

    def test_freeze(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("test")
    """)

    # Act
    result = pytester.runpytest("--freeze-no-write-new", "--tb=line")

    # Assert
    result.assert_outcomes(failed=1)
    result.stdout.re_match_lines([r".*No freeze assets found.*--freeze-update.*"])


def test_conflicting_write_new_flags(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    from pytest_freeze import FreezeAssertion

    def test_freeze(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("test")
    """)

    # Act
    result = pytester.runpytest("--freeze-no-write-new", "--freeze-write-new")

    # Assert
    assert result.ret != 0
    result.stderr.re_match_lines([r".*mutually exclusive.*"])


def test_force_with_no_write_new_errors(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    from pytest_freeze import FreezeAssertion

    def test_freeze(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("test")
    """)

    # Act
    result = pytester.runpytest("--freeze-force", "--freeze-no-write-new")

    # Assert
    assert result.ret != 0
    result.stderr.re_match_lines([r".*mutually exclusive.*"])


def test_conflicting_defer_failures_flags(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    from pytest_freeze import FreezeAssertion

    def test_freeze(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("test")
    """)

    # Act
    result = pytester.runpytest("--freeze-defer-failures", "--freeze-no-defer-failures")

    # Assert
    assert result.ret != 0
    result.stderr.re_match_lines([r".*mutually exclusive.*"])


def test_no_defer_failures_nonexistent_asset(
    pytester: Pytester, tmp_path: Path
) -> None:
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    from pytest_freeze import FreezeAssertion

    def test_freeze(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("value")
    """)

    # Act - no assets exist, defer_failures explicitly disabled
    result = pytester.runpytest("--freeze-no-defer-failures", "--tb=line")

    # Assert - should fail with direct pytest.fail message that includes 'Failed:'
    result.assert_outcomes(failed=1)
    result.stdout.re_match_lines(
        [r".*Failed: No freeze assets found\. Created `.new` file.*"]
    )


def test_no_defer_failures_overrides_write_new(
    pytester: Pytester, tmp_path: Path
) -> None:
    base_a = tmp_path / "test_no_defer_failures_overrides_write_new.py--test_freeze--a"
    base_b = tmp_path / "test_no_defer_failures_overrides_write_new.py--test_freeze--b"

    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))

    # First, create the baseline assets
    pytester.makepyfile("""
    from pytest_freeze import FreezeAssertion

    def test_freeze(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("baseline", asset_key="a")
        assert_freeze("baseline", asset_key="b")
    """)
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1)

    # Now create a test with two mismatches
    pytester.makepyfile("""
    from pytest_freeze import FreezeAssertion

    def test_freeze(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("changed_a", asset_key="a")
        # This line should NOT be reached when --freeze-no-defer-failures is used
        assert_freeze("changed_b", asset_key="b")
    """)

    # Act: Run with --freeze-no-defer-failures (write_new is on by default)
    result = pytester.runpytest("--freeze-no-defer-failures", "--tb=line")

    # Assert: Test should fail on the first mismatch only (not aggregated)
    result.assert_outcomes(failed=1)
    # The failure message should NOT mention "2 files" (aggregated), just the first one
    result.stdout.no_re_match_line(r".*2 files.*")
    # Should see the first asset mentioned in the traceback
    result.stdout.re_match_lines([r".*asset.*a.*"])

    # Verify .new file was written for asset "a" (first mismatch)
    new_file_a = base_a / "a.txt.new"
    assert new_file_a.exists(), f"Expected .new file at {new_file_a}"
    assert new_file_a.read_text() == "changed_a"

    # Verify NO .new file was written for asset "b" (second assertion was not reached)
    new_file_b = base_b / "b.txt.new"
    assert not new_file_b.exists(), f"Unexpected .new file at {new_file_b}"
