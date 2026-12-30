# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from pathlib import Path

import pytest


def test_duplicate_context(pytester: pytest.Pytester, tmp_path: Path) -> None:
    # Arrange
    conftest = f"""
    from pathlib import Path
    from pytest_freeze import CentralAssetStorage, InRepoFreezeContext, register_context

    def pytest_freeze_configure() -> None:
        for _ in range(2):
            register_context(
                "in-repo",
                InRepoFreezeContext,
                storage=CentralAssetStorage(path=Path({str(tmp_path)!r}))
            )
    """
    pytester.makeconftest(conftest)

    # Act
    result = pytester.runpytest("--tb=line")

    # Assert
    result.stderr.re_match_lines([r".*Context 'in-repo' is already registered.*"])


def test_missing_storage_raises(pytester: pytest.Pytester) -> None:
    # Arrange: Create a conftest that tries to register a context without providing storage
    conftest = """
    from pytest_freeze import InRepoFreezeContext, register_context

    def pytest_freeze_configure() -> None:
        register_context("in-repo", InRepoFreezeContext)
    """
    pytester.makeconftest(conftest)

    # Create a simple test file
    pytester.makepyfile(
        """
        def test_example():
            pass
        """
    )

    # Act
    result = pytester.runpytest("--tb=short")

    # Assert: Verify a TypeError is raised due to missing required storage argument
    result.stderr.fnmatch_lines(["*TypeError*storage*"])
