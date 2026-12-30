# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from __future__ import annotations

import json
import textwrap
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import polars as pl
from diffly import compare_frames
from upath import UPath

if TYPE_CHECKING:
    from diffly.metrics.data import DataMetric

from pytest_freeze.cli.compare._dircmp import Dircmp


@dataclass
class Comparison:
    """Result of comparing two assets.

    Attributes:
        diff: A markdown-formatted description of the differences.
        equal: ``True`` if the two assets are considered equal, ``False`` otherwise.
    """

    diff: str
    equal: bool


def compare_directories(
    lhs: UPath | Path,
    rhs: UPath | Path,
    *,
    data_metrics: Mapping[str, DataMetric] | None = None,
    data_metrics_min_rows: int = 0,
    percentage_decimals: int = 4,
) -> Comparison:
    """Compare two directories and produce a markdown summary of the differences.

    Files that differ byte-wise but are semantically equivalent (currently only
    parquet files compared via `compare_parquets`) are reclassified as equal so
    they don't add noise to the rendered output.

    Args:
        lhs: Path to the left directory.
        rhs: Path to the right directory.
        data_metrics: When set, these per-column data metrics are included in the diff
            of each parquet file. ``None`` (or an empty mapping) disables data
            metrics entirely.
        percentage_decimals: Number of decimal places in percentage outputs.
        data_metrics_min_rows: Minimum number of rows both sides must have before
            ``data_metrics`` are shown.

    Returns:
        A `Comparison` whose ``diff`` is a markdown summary of added,
        removed, unchanged and changed files.
    """
    lhs = UPath(lhs)
    rhs = UPath(rhs)
    dircmp = Dircmp(lhs, rhs)

    same_files = list(dircmp.same_files)
    diff_files: list[tuple[UPath, UPath, Comparison | None]] = []
    for lhs_file, rhs_file in dircmp.diff_files:
        if lhs_file.suffix == ".parquet" and rhs_file.suffix == ".parquet":
            details = compare_parquets(
                lhs_file,
                rhs_file,
                sensitive=True,
                data_metrics=data_metrics,
                data_metrics_min_rows=data_metrics_min_rows,
                percentage_decimals=percentage_decimals,
            )
            if details.equal:
                same_files.append((lhs_file, rhs_file))
            else:
                diff_files.append((lhs_file, rhs_file, details))
        else:
            diff_files.append((lhs_file, rhs_file, None))

    if (
        len(dircmp.left_only) == 0
        and len(dircmp.right_only) == 0
        and len(diff_files) == 0
    ):
        return Comparison(diff="**No diff!**", equal=True)

    diff = ""

    if (n_files := len(dircmp.right_only)) > 0:
        diff += f"<details><summary><b>{n_files} files added</b></summary>\n\n"
        for file in sorted(dircmp.right_only):
            diff += f"- `{file.relative_to(rhs).as_posix()}`\n"
        diff += "\n\n</details>\n\n"

    if (n_files := len(dircmp.left_only)) > 0:
        diff += f"<details><summary><b>{n_files} files removed</b></summary>\n\n"
        for file in sorted(dircmp.left_only):
            diff += f"- `{file.relative_to(lhs).as_posix()}`\n"
        diff += "\n\n</details>\n\n"

    if (n_files := len(same_files)) > 0:
        diff += f"<details><summary><b>{n_files} files unchanged</b></summary>\n\n"
        for _, rhs_file in sorted(same_files):
            diff += f"- `{rhs_file.relative_to(rhs).as_posix()}`\n"
        diff += "\n\n</details>\n\n"

    if (n_files := len(diff_files)) > 0:
        diff += f"<details><summary><b>{n_files} files changed</b></summary>\n\n"
        for _, rhs_file, computed_details in sorted(diff_files):
            name = rhs_file.relative_to(rhs).as_posix()
            if computed_details is not None:
                diff += f"- <details><summary><code>{name}</code></summary>\n\n"
                diff += textwrap.indent(computed_details.diff, "  ")
                diff += "\n\n  </details>\n"
            else:
                diff += f"- `{name}`\n"
        diff += "\n\n</details>"

    return Comparison(diff=diff, equal=False)


def compare_parquets(
    lhs: UPath | Path,
    rhs: UPath | Path,
    *,
    sensitive: bool,
    data_metrics: Mapping[str, DataMetric] | None = None,
    data_metrics_min_rows: int = 0,
    percentage_decimals: int = 4,
) -> Comparison:
    """Compare two parquet files semantically using `diffly`.

    Args:
        lhs: Path to the left parquet file.
        rhs: Path to the right parquet file.
        sensitive: Whether the contents are considered sensitive. When ``True``,
            top-K column changes are omitted from the diff summary.
        data_metrics: When set, a "Data Inspection" section with these per-column data
            metrics is added to the summary. ``None`` disables data metrics entirely.
        percentage_decimals: Number of decimal places in percentage outputs.
        data_metrics_min_rows: Minimum number of rows both sides must have before
            ``data_metrics`` are shown in the sensitive case.

    Returns:
        A `Comparison` describing the differences.
    """
    # Only use the primary key if both files share the same one. Otherwise we'd risk
    # using a column that exists in one frame but not the other.
    lhs_primary_key = _read_primary_key(lhs)
    rhs_primary_key = _read_primary_key(rhs)
    primary_key = (
        lhs_primary_key
        if (lhs_primary_key and lhs_primary_key == rhs_primary_key)
        else None
    )

    comparison = compare_frames(
        pl.scan_parquet(str(lhs)),
        pl.scan_parquet(str(rhs)),
        primary_key=primary_key,
    )
    # Surface the selected data metrics if they are requested and the comparison is either
    # non-sensitive or both sides have enough rows.
    show_data_metrics = bool(data_metrics) and (
        not sensitive
        or min(comparison.num_rows_left(), comparison.num_rows_right())
        >= data_metrics_min_rows
    )
    summary = comparison.summary(
        show_perfect_column_matches=False,
        top_k_column_changes=(0 if sensitive else 3),
        data_metrics=data_metrics if show_data_metrics else None,
        percentage_decimals=percentage_decimals,
    )
    return Comparison(
        diff=f"```\n{summary.format(pretty=False)}\n```",
        equal=comparison.equal(),
    )


def _read_primary_key(path: UPath | Path) -> list[str] | None:
    """Return the primary key encoded in a parquet file, or ``None`` if absent.

    Tries to read the ``primary_key`` metadata key, which allows for advanced comparison of parquet
    files.
    """
    if (meta := pl.read_parquet_metadata(str(path)).get("primary_key")) is not None:
        return json.loads(meta)
    return None
