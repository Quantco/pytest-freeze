# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from pathlib import Path

from pytest import Pytester

from pytest_freeze._deferred_failures import (
    DeferredFreezeFailure,
    format_deferred_failures,
)
from pytest_freeze._testing import in_repo_context_conftest


def test_defer_failures_collects_all_failures(
    pytester: Pytester, tmp_path: Path
) -> None:
    """With --freeze-defer-failures the test runs fully, then fails once with aggregated
    failure.

    This test also checks that:
    - assets are created with ``--freeze-update``
    - in defer mode assets are *not* overwritten when mismatching
    """
    base_a = tmp_path / "test_defer_failures_collects_all_failures.py--test_freeze--a"
    base_b = tmp_path / "test_defer_failures_collects_all_failures.py--test_freeze--b"

    pytester.makeconftest(in_repo_context_conftest(tmp_path))

    # First version creates assets
    pytester.makepyfile(
        """
        from pathlib import Path
        from pytest_freeze import FreezeAssertion

        def test_freeze(assert_freeze: FreezeAssertion, tmp_path: Path) -> None:
            assert_freeze("baseline", asset_key="a")
            assert_freeze("baseline", asset_key="b")
        """
    )
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1)

    # Second version mismatches but continues executing through the rest of the test
    pytester.makepyfile(
        """
        from pathlib import Path
        from pytest_freeze import FreezeAssertion

        def test_freeze(assert_freeze: FreezeAssertion, tmp_path: Path) -> None:
            assert_freeze("changed", asset_key="a")
            assert_freeze("changed", asset_key="b")
        """
    )

    result = pytester.runpytest("--freeze-defer-failures", "--tb=line")
    result.assert_outcomes(failed=1)

    # Check that both failures are reported
    result.stdout.re_match_lines(
        [
            r".*Freeze test differences found in 2 files\..*",
            r".*- .*a.*",
            r".*- .*b.*",
        ]
    )

    # The original assets created in the first run should still contain the baseline.
    assert (base_a / "a.txt").read_text() == "baseline"
    assert (base_b / "b.txt").read_text() == "baseline"


def test_defer_failures_catches_non_assertion_exceptions(
    pytester: Pytester, tmp_path: Path
) -> None:
    """Regression test: in defer mode we also capture non-AssertionError exceptions.

    Prior to catching all exceptions in ``FreezeAssertion._execute_assert``, errors like
    missing assets (e.g. FileNotFoundError) would abort the test immediately even with
    ``--freeze-defer-failures``.
    """
    pytester.makeconftest(in_repo_context_conftest(tmp_path))

    # Create a baseline asset
    pytester.makepyfile(
        """
        from pytest_freeze import FreezeAssertion

        def test_freeze(assert_freeze: FreezeAssertion) -> None:
            assert_freeze("baseline")
        """
    )
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1)

    # Trigger a non-AssertionError during comparison.
    # We do this by passing an explicit comparator that fails when parsing the existing asset.
    pytester.makepyfile(
        """
        from pytest_freeze import FreezeAssertion
        from pytest_freeze.comparators.integer import IntegerComparator

        def test_freeze(assert_freeze: FreezeAssertion) -> None:
            assert_freeze(123, comparator=IntegerComparator())
        """
    )
    result = pytester.runpytest("--freeze-defer-failures", "--tb=line")

    # The test should run to completion but be reported as failed due to the deferred failure.
    result.assert_outcomes(failed=1)
    # The aggregated message should mention differences found in 1 file.
    result.stdout.re_match_lines(
        [
            r".*Freeze test differences found in 1 file\..*",
        ]
    )


def test_defer_failures_emits_no_warnings(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange: a missing asset results in a deferred failure by default
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile(
        """
        from pytest_freeze import FreezeAssertion

        def test_freeze(assert_freeze: FreezeAssertion) -> None:
            assert_freeze("value")
        """
    )

    # Act
    result = pytester.runpytest()

    # Assert
    result.assert_outcomes(failed=1, warnings=0)


def test_format_deferred_failures_labels_new_assets_by_key() -> None:
    # Arrange
    failures = [
        DeferredFreezeFailure(asset_path=None, message="msg", asset_key="key1"),
    ]

    # Act
    formatted = format_deferred_failures(failures)

    # Assert
    assert "(new asset: key1)" in formatted
