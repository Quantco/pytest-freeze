# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from pathlib import Path

from _pytest.pytester import RunResult
from pytest import Pytester

from pytest_freeze._testing import in_repo_context_conftest


def _summary_rows(result: RunResult) -> list[str]:
    """Extract the content rows of the freeze summary section.

    Returns every line between the ``freeze summary`` separator and the next
    pytest section separator (which always starts with ``=``).
    """
    lines = result.stdout.lines
    start = next(i for i, line in enumerate(lines) if "freeze summary" in line)
    rows: list[str] = []
    for line in lines[start + 1 :]:
        if line.startswith("="):
            break
        rows.append(line)
    return rows


def test_summary_reports_new_files(pytester: Pytester, tmp_path: Path) -> None:
    """A `.new` file written on mismatch shows up in the freeze summary."""
    pytester.makeconftest(in_repo_context_conftest(tmp_path))

    # Create baseline assets.
    pytester.makepyfile(
        """
        from pytest_freeze import FreezeAssertion

        def test_freeze(assert_freeze: FreezeAssertion) -> None:
            assert_freeze("baseline")
        """
    )
    pytester.runpytest("--freeze-update").assert_outcomes(passed=1)

    # Change the value: default write_new mode writes a `.new` file.
    pytester.makepyfile(
        """
        from pytest_freeze import FreezeAssertion

        def test_freeze(assert_freeze: FreezeAssertion) -> None:
            assert_freeze("changed")
        """
    )
    result = pytester.runpytest("--freeze-write-new")
    assert _summary_rows(result) == [
        "Wrote 1 `.new` candidate asset(s) for review:",
        "  test_summary_reports_new_files.py--test_freeze",
        "Run `pytest-freeze update` to accept the `.new` files",
        "Detected 1 freeze mismatch(es):",
        "  test_summary_reports_new_files.py--test_freeze",
    ]


def test_summary_reports_updated_assets(pytester: Pytester, tmp_path: Path) -> None:
    """Assets created via --freeze-update are listed in the summary."""
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile(
        """
        from pytest_freeze import FreezeAssertion

        def test_freeze(assert_freeze: FreezeAssertion) -> None:
            assert_freeze("baseline")
        """
    )
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1)
    assert _summary_rows(result) == [
        "Updated/created 1 freeze asset(s):",
        "  test_summary_reports_updated_assets.py--test_freeze",
    ]


def test_summary_reports_stale_deleted(pytester: Pytester, tmp_path: Path) -> None:
    """Stale assets deleted with --freeze-delete-unused are reported."""
    pytester.makeconftest(in_repo_context_conftest(tmp_path))

    # Create two assets.
    pytester.makepyfile(
        """
        from pytest_freeze import FreezeAssertion

        def test_freeze(assert_freeze: FreezeAssertion) -> None:
            assert_freeze("a", asset_key="a")
            assert_freeze("b", asset_key="b")
        """
    )
    pytester.runpytest("--freeze-update").assert_outcomes(passed=1)

    # Only use one asset now; the other becomes stale and is deleted.
    pytester.makepyfile(
        """
        from pytest_freeze import FreezeAssertion

        def test_freeze(assert_freeze: FreezeAssertion) -> None:
            assert_freeze("a", asset_key="a")
        """
    )
    result = pytester.runpytest("--freeze-delete-unused")
    result.assert_outcomes(passed=1)
    assert _summary_rows(result) == [
        "Deleted 1 stale (unused) freeze asset(s):",
        "  test_summary_reports_stale_deleted.py--test_freeze[b]",
    ]


def test_summary_reports_stale_found(pytester: Pytester, tmp_path: Path) -> None:
    """Stale assets that fail the run are reported with a hint."""
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile(
        """
        from pytest_freeze import FreezeAssertion

        def test_freeze(assert_freeze: FreezeAssertion) -> None:
            assert_freeze("a", asset_key="a")
            assert_freeze("b", asset_key="b")
        """
    )
    pytester.runpytest("--freeze-update").assert_outcomes(passed=1)

    pytester.makepyfile(
        """
        from pytest_freeze import FreezeAssertion

        def test_freeze(assert_freeze: FreezeAssertion) -> None:
            assert_freeze("a", asset_key="a")
        """
    )
    result = pytester.runpytest()
    result.assert_outcomes(passed=1, errors=1)
    assert _summary_rows(result) == [
        "Found 1 stale (unused) freeze asset(s):",
        "  test_summary_reports_stale_found.py--test_freeze[b]",
        "Use `--freeze-delete-unused` to delete them, "
        "or `--freeze-ignore-unused` to ignore.",
    ]


def test_summary_reports_failures(pytester: Pytester, tmp_path: Path) -> None:
    """Freeze mismatches are reported in the summary."""
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile(
        """
        from pytest_freeze import FreezeAssertion

        def test_freeze(assert_freeze: FreezeAssertion) -> None:
            assert_freeze("baseline")
        """
    )
    pytester.runpytest("--freeze-update").assert_outcomes(passed=1)

    pytester.makepyfile(
        """
        from pytest_freeze import FreezeAssertion

        def test_freeze(assert_freeze: FreezeAssertion) -> None:
            assert_freeze("changed")
        """
    )
    result = pytester.runpytest("--freeze-no-write-new")
    result.assert_outcomes(failed=1)
    assert _summary_rows(result) == [
        "Detected 1 freeze mismatch(es):",
        "  test_summary_reports_failures.py--test_freeze",
    ]


def test_no_summary_on_clean_run(pytester: Pytester, tmp_path: Path) -> None:
    """A clean run (nothing to report) does not print a freeze summary."""
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile(
        """
        from pytest_freeze import FreezeAssertion

        def test_freeze(assert_freeze: FreezeAssertion) -> None:
            assert_freeze("value")
        """
    )
    pytester.runpytest("--freeze-update").assert_outcomes(passed=1)

    result = pytester.runpytest()
    result.assert_outcomes(passed=1)
    assert "freeze summary" not in result.stdout.str()
