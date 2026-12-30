# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

import pytest

from pytest_freeze._failure_info import FreezeFailureInfo


@pytest.hookspec
def pytest_freeze_configure() -> None:
    """Configure the `pytest-freeze` plugin.

    Use this hook to configure contexts and comparators.
    Call [`register_context`][pytest_freeze.register_context] to register freeze
    contexts and [`register_comparator`][pytest_freeze.register_comparator] to register
    comparators for custom types.
    """


@pytest.hookspec
def pytest_freeze_on_failure(failure_info: FreezeFailureInfo) -> None:
    """Called when a freeze assertion fails.

    This hook is invoked whenever a freeze test assertion detects a mismatch
    between the actual value and the frozen asset. It is called at the time of
    detection, regardless of whether the failure is raised immediately or deferred.

    Args:
        failure_info: A dataclass containing all information about the failure,
            including the test ID, asset key, value, comparator, asset path,
            freeze context, and the exception that was raised.
    """
