# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from pathlib import Path

from pytest import Pytester


def _conftest_with_failure_hook(tmp_path: Path) -> str:
    return f"""
import pytest
from pathlib import Path
from pytest_freeze import InRepoFreezeContext, register_context, FreezeFailureInfo
from pytest_freeze._context.asset_storage import CentralAssetStorage

def pytest_freeze_configure() -> None:
    register_context(
        "in-repo",
        InRepoFreezeContext,
        storage=CentralAssetStorage(path=Path({str(tmp_path)!r}))
    )

_failure_hook_calls: list[FreezeFailureInfo] = []

def pytest_freeze_on_failure(failure_info: FreezeFailureInfo):
    _failure_hook_calls.append(failure_info)

@pytest.fixture
def failure_hook_calls() -> list[FreezeFailureInfo]:
    return _failure_hook_calls
"""


def test_failure_hook_is_called_on_mismatch(pytester: Pytester, tmp_path: Path) -> None:
    """The pytest_freeze_on_failure hook is called when a freeze assertion fails."""
    pytester.makeconftest(_conftest_with_failure_hook(tmp_path))

    # First: create baseline assets
    pytester.makepyfile(
        """
        from pytest_freeze import FreezeAssertion

        def test_freeze(assert_freeze: FreezeAssertion) -> None:
            assert_freeze("baseline")
        """
    )
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1)

    # Second: change the value to trigger a mismatch and verify hook is called
    pytester.makepyfile(
        """
        import pytest
        from pytest_freeze import FreezeAssertion

        def test_freeze(assert_freeze: FreezeAssertion, failure_hook_calls) -> None:
            assert_freeze("changed")

        def test_hook_was_called(failure_hook_calls) -> None:
            # This test runs after test_freeze and checks that the hook was called
            assert len(failure_hook_calls) == 1
            info = failure_hook_calls[0]
            assert "test_failure_hook_is_called_on_mismatch.py--test_freeze" in info.test_id
            assert isinstance(info.exception, AssertionError)
        """
    )
    result = pytester.runpytest("--freeze-no-write-new")
    # test_freeze fails, test_hook_was_called passes
    result.assert_outcomes(passed=1, failed=1)


def test_failure_hook_is_called_with_deferred_failures(
    pytester: Pytester, tmp_path: Path
) -> None:
    """The pytest_freeze_on_failure hook is called even when failures are deferred."""
    pytester.makeconftest(_conftest_with_failure_hook(tmp_path))

    # First: create baseline assets
    pytester.makepyfile(
        """
        from pytest_freeze import FreezeAssertion

        def test_freeze(assert_freeze: FreezeAssertion) -> None:
            assert_freeze("baseline_a", asset_key="a")
            assert_freeze("baseline_b", asset_key="b")
        """
    )
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1)

    # Second: change values to trigger mismatches with deferred failures
    # Clear the deferred failures attribute at the end of the test to suppress
    # the aggregated failure, allowing us to check the hook calls incrementally
    pytester.makepyfile(
        """
        import pytest
        from pytest_freeze import FreezeAssertion

        def test_freeze(
            assert_freeze: FreezeAssertion,
            failure_hook_calls,
            request,
        ) -> None:
            assert len(failure_hook_calls) == 0

            assert_freeze("changed_a", asset_key="a")
            assert len(failure_hook_calls) == 1

            assert_freeze("changed_b", asset_key="b")
            assert len(failure_hook_calls) == 2

            # Clear deferred failures to prevent the aggregated failure.
            # If the attribute doesn't exist, the test fails (ensuring deferred
            # failures were actually recorded).
            delattr(request.node, "__pytest_freeze_deferred_failures")
        """
    )
    result = pytester.runpytest("--freeze-defer-failures", "--freeze-no-write-new")
    # test_freeze passes because deferred failures are cleared at the end
    result.assert_outcomes(passed=1)


def test_failure_hook_not_called_on_success(pytester: Pytester, tmp_path: Path) -> None:
    """The pytest_freeze_on_failure hook is NOT called when assertions pass."""
    pytester.makeconftest(_conftest_with_failure_hook(tmp_path))

    # First: create baseline assets
    pytester.makepyfile(
        """
        from pytest_freeze import FreezeAssertion

        def test_freeze(assert_freeze: FreezeAssertion) -> None:
            assert_freeze("value")
        """
    )
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1)

    # Second: run again with the same value - should pass without calling hook
    pytester.makepyfile(
        """
        import pytest
        from pytest_freeze import FreezeAssertion

        def test_freeze(assert_freeze: FreezeAssertion) -> None:
            assert_freeze("value")

        def test_hook_was_not_called(failure_hook_calls) -> None:
            assert len(failure_hook_calls) == 0
        """
    )
    result = pytester.runpytest()
    result.assert_outcomes(passed=2)


def test_failure_hook_receives_correct_failure_info(
    pytester: Pytester, tmp_path: Path
) -> None:
    """The pytest_freeze_on_failure hook receives all FreezeFailureInfo fields."""
    pytester.makeconftest(_conftest_with_failure_hook(tmp_path))

    # First: create baseline assets with a specific key
    pytester.makepyfile(
        """
        from pytest_freeze import FreezeAssertion

        def test_freeze(assert_freeze: FreezeAssertion) -> None:
            assert_freeze("baseline", asset_key="my_key")
        """
    )
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1)

    # Second: trigger mismatch and verify all fields are passed correctly
    pytester.makepyfile(
        """
        import pytest
        from pytest_freeze import FreezeAssertion

        def test_freeze(assert_freeze: FreezeAssertion) -> None:
            assert_freeze("the_new_value", asset_key="my_key")

        def test_hook_received_correct_info(failure_hook_calls) -> None:
            from pytest_freeze import InRepoFreezeContext
            from pytest_freeze.comparators.string import StringComparator

            assert len(failure_hook_calls) == 1
            info = failure_hook_calls[0]

            # Verify all fields of FreezeFailureInfo
            assert info.test_id == "test_failure_hook_receives_correct_failure_info.py--test_freeze"
            assert info.asset_key == "my_key"
            assert info.value == "the_new_value"
            assert "test_freeze--my_key/my_key.txt" in info.src_asset_path.as_posix()
            assert isinstance(info.comparator, StringComparator)
            assert isinstance(info.freeze_context, InRepoFreezeContext)
            assert isinstance(info.exception, AssertionError)
        """
    )
    result = pytester.runpytest("--freeze-no-write-new")
    result.assert_outcomes(passed=1, failed=1)
