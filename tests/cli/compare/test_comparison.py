# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

import json
import re
from pathlib import Path
from typing import Literal

import dataframely as dy
import polars as pl
import pytest
from diffly.metrics.data import DEFAULT_DATA_METRICS
from upath import UPath

from pytest_freeze.cli.compare._comparison import (
    _read_primary_key,
    compare_directories,
    compare_parquets,
)


class TestSchema(dy.Schema):
    a = dy.Integer(primary_key=True)
    b = dy.Integer()


def _section(
    diff: str, category: Literal["added", "removed", "unchanged", "changed"]
) -> str:
    """Return the rendered block for a single category of a directory comparison."""
    pattern = (
        rf"<b>\d+ files {category}</b></summary>"
        r"(.+?)"
        r"(?=<details><summary><b>\d+ files |\Z)"
    )
    match = re.search(pattern, diff, re.DOTALL)
    assert match is not None, f"section {category!r} not found in diff"
    return match.group(1)


# ----------------------------------- PRIMARY KEY ------------------------------------ #


def test_read_primary_key_from_metadata_fallback(tmp_path: Path) -> None:
    # Arrange
    path = tmp_path / "df.parquet"
    pl.DataFrame({"a": [1]}).write_parquet(
        str(path), metadata={"primary_key": json.dumps(["a"])}
    )

    # Act
    key = _read_primary_key(path)

    # Assert
    assert key == ["a"]


def test_read_primary_key_returns_none_when_absent(tmp_path: Path) -> None:
    # Arrange
    path = tmp_path / "df.parquet"
    pl.DataFrame({"a": [1]}).write_parquet(str(path))

    # Act
    key = _read_primary_key(path)

    # Assert
    assert key is None


# ---------------------------------- COMPARE PARQUETS -------------------------------- #


def test_compare_parquets_equal_with_matching_primary_key(tmp_path: Path) -> None:
    # Arrange
    lhs = tmp_path / "lhs.parquet"
    rhs = tmp_path / "rhs.parquet"
    df = TestSchema.sample(5)
    df.write_parquet(str(lhs), metadata={"primary_key": json.dumps(["a"])})
    df.write_parquet(str(rhs), metadata={"primary_key": json.dumps(["a"])})

    # Act
    result = compare_parquets(lhs, rhs, sensitive=False)

    # Assert
    assert result.equal
    assert "Data frames match exactly" in result.diff


@pytest.mark.parametrize("sensitive", [True, False])
def test_compare_parquets_differ_respects_sensitivity(
    sensitive: bool, tmp_path: Path
) -> None:
    # Arrange
    lhs = tmp_path / "lhs.parquet"
    rhs = tmp_path / "rhs.parquet"
    pl.DataFrame({"a": [1, 2], "b": [3, 4]}).write_parquet(
        str(lhs), metadata={"primary_key": json.dumps(["a"])}
    )
    pl.DataFrame({"a": [1, 2], "b": [3, 99]}).write_parquet(
        str(rhs), metadata={"primary_key": json.dumps(["a"])}
    )

    # Act
    result = compare_parquets(lhs, rhs, sensitive=sensitive)

    # Assert
    assert not result.equal
    assert "1  unequal" in result.diff
    assert ("4 -> 99" in result.diff) == (not sensitive)


def test_compare_parquets_omits_data_metrics_by_default(tmp_path: Path) -> None:
    # Arrange
    lhs = tmp_path / "lhs.parquet"
    rhs = tmp_path / "rhs.parquet"
    df = TestSchema.sample(10)
    df.write_parquet(str(lhs), metadata={"primary_key": json.dumps(["a"])})
    TestSchema.sample(10).write_parquet(
        str(rhs), metadata={"primary_key": json.dumps(["a"])}
    )

    # Act
    result = compare_parquets(lhs, rhs, sensitive=False)

    # Assert: no data metrics section unless explicitly requested.
    assert "Data Inspection" not in result.diff


def test_compare_parquets_shows_only_selected_data_metrics(tmp_path: Path) -> None:
    # Arrange
    lhs = tmp_path / "lhs.parquet"
    rhs = tmp_path / "rhs.parquet"
    pl.DataFrame({"a": list(range(5)), "b": [0, 1, 2, 3, 4]}).write_parquet(
        str(lhs), metadata={"primary_key": json.dumps(["a"])}
    )
    pl.DataFrame({"a": list(range(5)), "b": [0, 1, 2, 3, 99]}).write_parquet(
        str(rhs), metadata={"primary_key": json.dumps(["a"])}
    )

    # Act: only the "Mean" metric is requested.
    result = compare_parquets(
        lhs,
        rhs,
        sensitive=False,
        data_metrics={"Mean": DEFAULT_DATA_METRICS["Mean"]},
    )

    # Assert: the section shows only the selected metric.
    assert "Data Inspection" in result.diff
    assert "Mean" in result.diff
    assert "Median" not in result.diff


@pytest.mark.parametrize(
    ("sensitive", "min_rows", "should_include_metrics"),
    [
        # Sensitive: Threshold is relevant
        (True, 5, True),
        (True, 6, False),
        # Not sensitive: Threshold is irrelevant
        (False, 100, True),
    ],
)
def test_compare_parquets_data_metrics_row_gate(
    tmp_path: Path, sensitive: bool, min_rows: int, should_include_metrics: bool
) -> None:
    # Arrange
    lhs = tmp_path / "lhs.parquet"
    rhs = tmp_path / "rhs.parquet"
    pl.DataFrame({"a": list(range(5)), "b": [0, 1, 2, 3, 4]}).write_parquet(
        str(lhs), metadata={"primary_key": json.dumps(["a"])}
    )
    pl.DataFrame({"a": list(range(5)), "b": [0, 1, 2, 3, 99]}).write_parquet(
        str(rhs), metadata={"primary_key": json.dumps(["a"])}
    )

    # Act
    result = compare_parquets(
        lhs,
        rhs,
        sensitive=sensitive,
        data_metrics=DEFAULT_DATA_METRICS,
        data_metrics_min_rows=min_rows,
    )

    # Assert
    assert ("Data Inspection" in result.diff) == should_include_metrics


def test_compare_directories_forwards_data_metrics(tmp_path: Path) -> None:
    # Arrange
    lhs = tmp_path / "lhs"
    rhs = tmp_path / "rhs"
    lhs.mkdir()
    rhs.mkdir()
    pl.DataFrame({"a": list(range(5)), "b": [0, 1, 2, 3, 4]}).write_parquet(
        str(lhs / "df.parquet"), metadata={"primary_key": json.dumps(["a"])}
    )
    pl.DataFrame({"a": list(range(5)), "b": [0, 1, 2, 3, 99]}).write_parquet(
        str(rhs / "df.parquet"), metadata={"primary_key": json.dumps(["a"])}
    )

    # Act
    result = compare_directories(
        lhs, rhs, data_metrics=DEFAULT_DATA_METRICS, data_metrics_min_rows=5
    )

    # Assert
    assert "Data Inspection" in result.diff


def test_compare_parquets_drops_mismatched_primary_keys(tmp_path: Path) -> None:
    # Arrange
    lhs = tmp_path / "lhs.parquet"
    rhs = tmp_path / "rhs.parquet"
    pl.DataFrame({"a": [1, 2], "b": [3, 4]}).write_parquet(
        str(lhs), metadata={"primary_key": json.dumps(["a"])}
    )
    pl.DataFrame({"a": [1, 2], "b": [3, 5]}).write_parquet(
        str(rhs), metadata={"primary_key": json.dumps(["b"])}
    )

    # Act
    result = compare_parquets(lhs, rhs, sensitive=False)

    # Assert: with no shared primary key, the comparison still finds that there is a diff
    # but does not generate a detailed comparison
    assert not result.equal
    assert "the data frames do not match exactly" in result.diff


# --------------------------------- COMPARE DIRECTORIES ------------------------------ #


def test_compare_directories_no_diff(tmp_path: Path) -> None:
    # Arrange
    lhs = tmp_path / "lhs"
    rhs = tmp_path / "rhs"
    lhs.mkdir()
    rhs.mkdir()
    (lhs / "x.txt").write_text("same")
    (rhs / "x.txt").write_text("same")

    # Act
    result = compare_directories(lhs, rhs)

    # Assert
    assert result.equal
    assert result.diff == "**No diff!**"


def test_compare_directories_renders_added_removed_unchanged_changed(
    tmp_path: Path,
) -> None:
    # Arrange
    lhs = tmp_path / "lhs"
    rhs = tmp_path / "rhs"
    (lhs / "sub").mkdir(parents=True)
    (rhs / "sub").mkdir(parents=True)
    (lhs / "sub" / "same.txt").write_text("ok")
    (rhs / "sub" / "same.txt").write_text("ok")
    (lhs / "removed.txt").write_text("removed")
    (rhs / "added.txt").write_text("added")
    (lhs / "changed.txt").write_text("old")
    (rhs / "changed.txt").write_text("new")

    # Act
    result = compare_directories(lhs, rhs)

    # Assert
    assert not result.equal
    assert "1 files added" in result.diff
    assert "`added.txt`" in _section(result.diff, "added")
    assert "1 files removed" in result.diff
    assert "`removed.txt`" in _section(result.diff, "removed")
    assert "1 files unchanged" in result.diff
    assert "`sub/same.txt`" in _section(result.diff, "unchanged")
    assert "1 files changed" in result.diff
    assert "`changed.txt`" in _section(result.diff, "changed")


def test_compare_directories_promotes_equal_parquets_to_unchanged(
    tmp_path: Path,
) -> None:
    # Arrange: write the same logical content with different physical bytes.
    lhs = tmp_path / "lhs"
    rhs = tmp_path / "rhs"
    lhs.mkdir()
    rhs.mkdir()
    df = pl.DataFrame({"a": [1, 2], "b": [3, 4]})
    pl.DataFrame(df).write_parquet(
        str(lhs / "df.parquet"), metadata={"primary_key": json.dumps(["a"])}
    )
    pl.DataFrame(df).write_parquet(
        str(rhs / "df.parquet"),
        metadata={"primary_key": json.dumps(["a"]), "extra": "marker"},
    )

    # Sanity-check: the files differ byte-wise.
    assert (lhs / "df.parquet").read_bytes() != (rhs / "df.parquet").read_bytes()

    # Act
    result = compare_directories(lhs, rhs)

    # Assert
    assert result.equal
    assert result.diff == "**No diff!**"


@pytest.mark.parametrize("only_side", ["left", "right"])
def test_compare_directories_handles_only_one_side_present(
    tmp_path: Path, only_side: str
) -> None:
    # Arrange
    lhs = tmp_path / "lhs"
    rhs = tmp_path / "rhs"
    lhs.mkdir()
    rhs.mkdir()
    if only_side == "left":
        (lhs / "x.txt").write_text("only on left")
    else:
        (rhs / "x.txt").write_text("only on right")

    # Act
    result = compare_directories(lhs, rhs)

    # Assert
    assert not result.equal
    if only_side == "left":
        assert "1 files removed" in result.diff
        assert "`x.txt`" in _section(result.diff, "removed")
    else:
        assert "1 files added" in result.diff
        assert "`x.txt`" in _section(result.diff, "added")


def test_compare_directories_one_sided_directory_lists_all_files(
    tmp_path: Path,
) -> None:
    # Arrange: a whole directory only exists on one side. Its descendants must be
    # expanded into the right_only / left_only buckets.
    lhs = tmp_path / "lhs"
    rhs = tmp_path / "rhs"
    lhs.mkdir()
    rhs.mkdir()
    (rhs / "new_dir").mkdir()
    (rhs / "new_dir" / "a.txt").write_text("a")
    (rhs / "new_dir" / "b.txt").write_text("b")

    # Act
    result = compare_directories(lhs, rhs)

    # Assert
    assert not result.equal
    assert "2 files added" in result.diff
    added = _section(result.diff, "added")
    assert "new_dir/a.txt" in added
    assert "new_dir/b.txt" in added


def test_compare_directories_handles_file_vs_directory_type_mismatch(
    tmp_path: Path,
) -> None:
    # Arrange: the same name is a file on the left and a directory on the right.
    lhs = tmp_path / "lhs"
    rhs = tmp_path / "rhs"
    lhs.mkdir()
    rhs.mkdir()
    (lhs / "x").write_text("file content")
    (rhs / "x").mkdir()
    (rhs / "x" / "inner.txt").write_text("inner")

    # Act
    result = compare_directories(lhs, rhs)

    # Assert: the file is treated as removed, the directory's contents as added.
    assert not result.equal
    assert "1 files removed" in result.diff
    assert "`x`" in _section(result.diff, "removed")
    assert "1 files added" in result.diff
    assert "x/inner.txt" in _section(result.diff, "added")


def test_compare_directories_renders_changed_parquet_details(tmp_path: Path) -> None:
    # Arrange: a parquet file that differs semantically must be rendered with an
    # inline `<details>` block containing the diffly summary.
    lhs = tmp_path / "lhs"
    rhs = tmp_path / "rhs"
    lhs.mkdir()
    rhs.mkdir()
    pl.DataFrame({"a": [1, 2], "b": [3, 4]}).write_parquet(
        str(lhs / "df.parquet"), metadata={"primary_key": json.dumps(["a"])}
    )
    pl.DataFrame({"a": [1, 2], "b": [3, 99]}).write_parquet(
        str(rhs / "df.parquet"), metadata={"primary_key": json.dumps(["a"])}
    )

    # Act
    result = compare_directories(lhs, rhs)

    # Assert
    assert not result.equal
    changed = _section(result.diff, "changed")
    assert "<code>df.parquet</code>" in changed
    assert "1  unequal" in changed


# ----------------------------------------- S3 --------------------------------------- #


def test_compare_directories_no_diff_on_s3(s3_tmp_path: UPath) -> None:
    # Arrange
    lhs = s3_tmp_path / "lhs"
    rhs = s3_tmp_path / "rhs"
    (lhs / "x.txt").write_text("ok")
    (rhs / "x.txt").write_text("ok")

    # Act
    result = compare_directories(lhs, rhs)

    # Assert
    assert result.equal
    assert result.diff == "**No diff!**"


def test_compare_directories_renders_diff_on_s3(s3_tmp_path: UPath) -> None:
    # Arrange
    lhs = s3_tmp_path / "lhs"
    rhs = s3_tmp_path / "rhs"
    (lhs / "same.txt").write_text("ok")
    (rhs / "same.txt").write_text("ok")
    (lhs / "removed.txt").write_text("gone")
    (rhs / "added.txt").write_text("new")
    (lhs / "changed.txt").write_text("old")
    (rhs / "changed.txt").write_text("new")

    # Act
    result = compare_directories(lhs, rhs)

    # Assert
    assert not result.equal
    assert "1 files added" in result.diff
    assert "1 files removed" in result.diff
    assert "1 files unchanged" in result.diff
    assert "1 files changed" in result.diff
    assert "`added.txt`" in _section(result.diff, "added")
    assert "`removed.txt`" in _section(result.diff, "removed")
    assert "`changed.txt`" in _section(result.diff, "changed")
    assert "`same.txt`" in _section(result.diff, "unchanged")


def test_compare_directories_promotes_equal_parquets_to_unchanged_on_s3(
    s3_tmp_path: UPath,
) -> None:
    # Arrange: byte-different but semantically equal parquets stored on S3.
    lhs = s3_tmp_path / "lhs"
    rhs = s3_tmp_path / "rhs"
    df = pl.DataFrame({"a": [1, 2], "b": [3, 4]})
    pl.DataFrame(df).write_parquet(
        str(lhs / "df.parquet"), metadata={"primary_key": json.dumps(["a"])}
    )
    pl.DataFrame(df).write_parquet(
        str(rhs / "df.parquet"),
        metadata={"primary_key": json.dumps(["a"]), "extra": "marker"},
    )

    # Sanity check: the files differ byte-wise on S3.
    assert (lhs / "df.parquet").read_bytes() != (rhs / "df.parquet").read_bytes()

    # Act
    result = compare_directories(lhs, rhs)

    # Assert
    assert result.equal
    assert result.diff == "**No diff!**"
