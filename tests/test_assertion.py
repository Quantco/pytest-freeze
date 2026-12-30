# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from pathlib import Path

import pytest
from pytest import Pytester

from pytest_freeze._testing import in_repo_context_conftest


def test_explicit_comparator(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    from pytest_freeze import FreezeAssertion
    from pytest_freeze.comparators.string import StringComparator

    def test_str(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("test", comparator=StringComparator())
    """)

    # Act
    result = pytester.runpytest("--freeze-update")

    # Assert
    result.assert_outcomes(passed=1)


def test_unavailable_comparator(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    from pytest_freeze import FreezeAssertion

    class Dummy: ...

    def test_str(assert_freeze: FreezeAssertion) -> None:
        assert_freeze(Dummy())
    """)

    # Act
    result = pytester.runpytest("--freeze-update", "--tb=line")

    # Assert
    result.assert_outcomes(failed=1)
    result.stdout.re_match_lines([r".*No comparator found for type 'Dummy'.*"])


def test_error_message_includes_hint(pytester: Pytester, tmp_path: Path) -> None:
    """Test that assertion errors include the freeze-update hint."""

    def test_file_content(value_to_freeze: str) -> str:
        return f"""
    from upath import UPath
    from pytest_freeze import Comparator, FreezeAssertion

    class MsgComparator(Comparator[str]):
        @classmethod
        def _load_asset(cls, path: UPath, *, value_class: type[str] | None = None) -> str:
            return path.read_text()

        @classmethod
        def asset_name(cls, asset_key: str | None = None) -> str | None:
            return "value.txt"

        def freeze_asset(self, value: str, path: UPath) -> None:
            path.write_text(value)

        def assert_asset_equal(self, value: str, path: UPath) -> None:
            stored = self._load_asset(path)
            if stored != value:
                raise AssertionError(f"mismatch: {{stored!r}} != {{value!r}}")

    def test_freeze(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("{value_to_freeze}", comparator=MsgComparator())
"""

    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile(test_file_content("initial"))
    pytester.runpytest("--freeze-update")

    # Change value to trigger mismatch
    pytester.makepyfile(test_file_content("changed content"))

    # Run with --freeze-no-write-new to not enable deferred failures
    result = pytester.runpytest("--freeze-no-write-new", "--tb=line")
    result.assert_outcomes(failed=1)
    result.stdout.re_match_lines([r".*mismatch.*", r".*freeze-update.*"])


def test_value_error_does_not_include_freeze_update_hint(
    pytester: Pytester, tmp_path: Path
) -> None:
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile(
        """
    from upath import UPath
    from pytest_freeze import Comparator, FreezeAssertion

    class BadComparator(Comparator[str]):
        @classmethod
        def _load_asset(cls, path: UPath, *, value_class: type[str] | None = None) -> str:
            return path.read_text()

        @classmethod
        def asset_name(cls, asset_key: str | None = None) -> str | None:
            return "value.txt"

        def freeze_asset(self, value: str, path: UPath) -> None:
            path.write_text(value)

        def assert_asset_equal(self, value: str, path: UPath) -> None:
            raise ValueError("boom")

    def test_freeze(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("value", comparator=BadComparator())
"""
    )

    # Create baseline asset first, then trigger ValueError during comparison.
    pytester.runpytest("--freeze-update")
    result = pytester.runpytest("--freeze-no-write-new", "--tb=line")

    result.assert_outcomes(failed=1)
    result.stdout.re_match_lines([r".*ValueError: boom.*"])
    assert "freeze-update" not in result.stdout.str()


def test_error_message_includes_hint_for_argless_assertion(
    pytester: Pytester, tmp_path: Path
) -> None:
    """Test that assertion errors with no args still include the freeze-update hint."""
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    from upath import UPath
    from pytest_freeze import FreezeAssertion
    from pytest_freeze.comparators.string import StringComparator

    class ArglessAssertionComparator(StringComparator):
        def assert_asset_equal(self, value: str, path: UPath) -> None:
            raise AssertionError()

    def test_freeze(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("value", comparator=ArglessAssertionComparator())
    """)
    pytester.runpytest("--freeze-update")
    result = pytester.runpytest("--freeze-no-write-new", "--tb=line")
    result.assert_outcomes(failed=1)
    result.stdout.re_match_lines([r".*freeze-update.*"])


def test_update_without_changes_cleans_temp_dirs(
    pytester: Pytester, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test that --freeze-update doesn't leave orphaned temp directories."""
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    from pytest_freeze import FreezeAssertion

    def test_freeze(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("test")
    """)
    pytester.runpytest("--freeze-update")  # create initial assets

    # Act - run update again (no changes needed) with custom tempdir
    custom_tempdir = tmp_path / "tempdir"
    custom_tempdir.mkdir()
    monkeypatch.setattr("tempfile.tempdir", str(custom_tempdir))
    pytester.runpytest("--freeze-update")

    # Assert - no orphaned directories
    assert list(custom_tempdir.iterdir()) == []
