# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from __future__ import annotations

from dataclasses import dataclass, field

import pytest

# Stash key for storing the freeze run summary on the pytest config.
_summary_key = pytest.StashKey["FreezeRunSummary"]()


@dataclass
class FreezeAssetEvent:
    """A single asset-related event recorded during a freeze run."""

    test_id: str
    asset_key: str | None


@dataclass
class FreezeRunSummary:
    """Accumulates reportable freeze events across a whole pytest session.

    A single instance is stored on the pytest ``config`` stash in
    `pytest_configure` and rendered by `pytest_terminal_summary`.
    """

    #: Assets for which a ``.new`` candidate file was written (write_new mode).
    new_files: list[FreezeAssetEvent] = field(default_factory=list)
    #: Assets that were created or updated in place (``--freeze-update``/``--freeze-force``).
    updated_assets: list[FreezeAssetEvent] = field(default_factory=list)
    #: Stale (unused) assets that were deleted during the run.
    stale_deleted: list[FreezeAssetEvent] = field(default_factory=list)
    #: Stale (unused) assets that caused a failure during the run.
    stale_failed: list[FreezeAssetEvent] = field(default_factory=list)
    #: Freeze assertion mismatches detected during the run.
    failures: list[FreezeAssetEvent] = field(default_factory=list)

    def is_empty(self) -> bool:
        return not (
            self.new_files
            or self.updated_assets
            or self.stale_deleted
            or self.stale_failed
            or self.failures
        )


def init_summary(config: pytest.Config) -> FreezeRunSummary:
    """Create and store a fresh summary on the config stash."""
    summary = FreezeRunSummary()
    config.stash[_summary_key] = summary
    return summary


def get_summary(config: pytest.Config) -> FreezeRunSummary:
    """Get the freeze run summary stored on the config stash by `init_summary` in
    ``pytest_configure``."""
    return config.stash[_summary_key]


def _format_asset(event: FreezeAssetEvent) -> str:
    if event.asset_key is None:
        return event.test_id
    return f"{event.test_id}[{event.asset_key}]"


def render_summary(
    terminalreporter: pytest.TerminalReporter, summary: FreezeRunSummary
) -> None:
    """Write the freeze summary section to the terminal, if there were events."""
    if summary.is_empty():
        return

    terminalreporter.write_sep("=", "freeze summary")

    if summary.updated_assets:
        terminalreporter.write_line(
            f"Updated/created {len(summary.updated_assets)} freeze asset(s):"
        )
        for event in summary.updated_assets:
            terminalreporter.write_line(f"  {_format_asset(event)}")

    if summary.new_files:
        terminalreporter.write_line(
            f"Wrote {len(summary.new_files)} `.new` candidate asset(s) for review:"
        )
        for event in summary.new_files:
            terminalreporter.write_line(f"  {_format_asset(event)}")
        terminalreporter.write_line(
            "Run `pytest-freeze update` to accept the `.new` files"
        )

    if summary.stale_deleted:
        terminalreporter.write_line(
            f"Deleted {len(summary.stale_deleted)} stale (unused) freeze asset(s):"
        )
        for event in summary.stale_deleted:
            terminalreporter.write_line(f"  {_format_asset(event)}")

    if summary.stale_failed:
        terminalreporter.write_line(
            f"Found {len(summary.stale_failed)} stale (unused) freeze asset(s):"
        )
        for event in summary.stale_failed:
            terminalreporter.write_line(f"  {_format_asset(event)}")
        terminalreporter.write_line(
            "Use `--freeze-delete-unused` to delete them, "
            "or `--freeze-ignore-unused` to ignore."
        )

    if summary.failures:
        terminalreporter.write_line(
            f"Detected {len(summary.failures)} freeze mismatch(es):"
        )
        for event in summary.failures:
            terminalreporter.write_line(f"  {_format_asset(event)}")
