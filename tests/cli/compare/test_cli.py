# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

import json
from pathlib import Path

import polars as pl
import pytest
from typer.testing import CliRunner
from upath import UPath

from pytest_freeze._context._base import AssetPointer
from pytest_freeze.cli import compare

runner = CliRunner()


def _make_repo(tmp_path: Path, name: str, files: dict[str, bytes | str]) -> Path:
    """Create a fake repository directory with the given files."""
    repo = tmp_path / name
    repo.mkdir()
    for rel, content in files.items():
        target = repo / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            target.write_bytes(content)
        else:
            target.write_text(content)
    return repo


def _write_pointer(path: Path, freeze_path: Path | UPath) -> None:
    """Write a pointer JSON file mimicking pytest-freeze's local context format."""
    AssetPointer.make_new("local", UPath(freeze_path)).write(path)


# --------------------------------- TOP-LEVEL OPTIONS -------------------------------- #


@pytest.mark.parametrize(
    "extra_args",
    [
        # Neither mode specified.
        [],
        # Both modes specified.
        ["--in-repo-path", "assets", "--scan-root", "tests", "in-repo"],
    ],
)
def test_compare_rejects_invalid_modes(extra_args: list[str], tmp_path: Path) -> None:
    base = _make_repo(tmp_path, "base", {})
    head = _make_repo(tmp_path, "head", {})

    result = runner.invoke(
        compare,
        ["--base-path", str(base), "--head-path", str(head), "in-repo"] + extra_args,
    )
    assert result.exit_code == 2


def test_compare_rejects_nested_subdir(tmp_path: Path) -> None:
    # A nested --subdir fails loudly rather than silently finding no asset pairs.
    base = _make_repo(tmp_path, "base", {})
    head = _make_repo(tmp_path, "head", {})

    result = runner.invoke(
        compare,
        [
            "--base-path",
            str(base),
            "--head-path",
            str(head),
            "--scan-root",
            "tests",
            "--subdir",
            "_expectation/local",
            "local",
        ],
    )
    assert result.exit_code != 0
    assert "single directory name" in result.stderr


# ------------------------------------- IN-REPO -------------------------------------- #


def test_in_repo_diffs_only_changed_parquets(tmp_path: Path) -> None:
    # Arrange
    # Two repos with the same in-repo asset path.
    base = _make_repo(tmp_path, "base", {})
    head = _make_repo(tmp_path, "head", {})

    in_repo_path = Path("assets/freeze")
    (base / in_repo_path).mkdir(parents=True)
    (head / in_repo_path).mkdir(parents=True)

    # Same parquet (no diff entry expected).
    same_df = pl.DataFrame({"a": [1, 2]})
    same_df.write_parquet(str(base / in_repo_path / "same.parquet"))
    same_df.write_parquet(str(head / in_repo_path / "same.parquet"))

    # Differing parquet (will appear in output).
    pl.DataFrame({"a": [1, 2], "b": [3, 4]}).write_parquet(
        str(base / in_repo_path / "changed.parquet"),
        metadata={"primary_key": json.dumps(["a"])},
    )
    pl.DataFrame({"a": [1, 2], "b": [3, 99]}).write_parquet(
        str(head / in_repo_path / "changed.parquet"),
        metadata={"primary_key": json.dumps(["a"])},
    )

    # Non-parquet diff is ignored by `in-repo`.
    (base / in_repo_path / "notes.txt").write_text("old")
    (head / in_repo_path / "notes.txt").write_text("new")

    output_file = tmp_path / "out" / "in_repo.json"

    # Act
    result = runner.invoke(
        compare,
        [
            "--base-path",
            str(base),
            "--head-path",
            str(head),
            "--in-repo-path",
            str(in_repo_path),
            "--output-file",
            str(output_file),
            "in-repo",
        ],
    )

    # Assert
    assert result.exit_code == 0, result.stdout
    payload = json.loads(output_file.read_text())
    assert len(payload) == 1
    item = payload[0]
    assert item["path"] == str(in_repo_path / "changed.parquet")
    assert item["autoresolve"] is False
    assert item["body"].startswith("```\n")
    assert "1  unequal" in item["body"]
    assert item["body"].endswith("\n```")


def test_in_repo_data_metrics_shown_regardless_of_row_count(tmp_path: Path) -> None:
    base = _make_repo(tmp_path, "base", {})
    head = _make_repo(tmp_path, "head", {})

    in_repo_path = Path("assets/freeze")
    (base / in_repo_path).mkdir(parents=True)
    (head / in_repo_path).mkdir(parents=True)

    pl.DataFrame({"a": list(range(5)), "b": [0, 1, 2, 3, 4]}).write_parquet(
        str(base / in_repo_path / "changed.parquet"),
        metadata={"primary_key": json.dumps(["a"])},
    )
    pl.DataFrame({"a": list(range(5)), "b": [0, 1, 2, 3, 99]}).write_parquet(
        str(head / in_repo_path / "changed.parquet"),
        metadata={"primary_key": json.dumps(["a"])},
    )

    output_file = tmp_path / "out.json"

    # Act
    result = runner.invoke(
        compare,
        [
            "--base-path",
            str(base),
            "--head-path",
            str(head),
            "--in-repo-path",
            str(in_repo_path),
            "--output-file",
            str(output_file),
            "--data-metric",
            "Mean",
            "--data-metric",
            "Max",
            "in-repo",
        ],
    )

    # Assert: the selected metrics are shown even with only a few rows.
    assert result.exit_code == 0, result.stdout
    body = json.loads(output_file.read_text())[0]["body"]
    assert "Data Inspection" in body
    assert "Mean" in body
    assert "Max" in body
    assert "Median" not in body


def test_in_repo_rejects_unknown_data_metric(tmp_path: Path) -> None:
    # Arrange
    base = _make_repo(tmp_path, "base", {})
    head = _make_repo(tmp_path, "head", {})
    in_repo_path = Path("assets/freeze")
    (base / in_repo_path).mkdir(parents=True)
    (head / in_repo_path).mkdir(parents=True)

    # Act
    result = runner.invoke(
        compare,
        [
            "--base-path",
            str(base),
            "--head-path",
            str(head),
            "--in-repo-path",
            str(in_repo_path),
            "--data-metric",
            "Bogus",
            "in-repo",
        ],
    )

    # Assert
    assert result.exit_code != 0
    assert "Unknown data metric" in result.stderr


# --------------------------------------- LOCAL -------------------------------------- #


def test_local_diffs_directories_via_pointers(tmp_path: Path) -> None:
    # Arrange
    base = _make_repo(tmp_path, "base", {})
    head = _make_repo(tmp_path, "head", {})
    in_repo_path = Path("assets/freeze")
    (base / in_repo_path).mkdir(parents=True)
    (head / in_repo_path).mkdir(parents=True)

    # Differing pointer: backing freeze directories differ.
    base_freeze = tmp_path / "base_freeze"
    head_freeze = tmp_path / "head_freeze"
    base_freeze.mkdir()
    head_freeze.mkdir()
    (base_freeze / "value.txt").write_text("old")
    (head_freeze / "value.txt").write_text("new")
    _write_pointer(base / in_repo_path / "asset.json", base_freeze)
    _write_pointer(head / in_repo_path / "asset.json", head_freeze)

    # Non-JSON file is ignored by `local`.
    (base / in_repo_path / "ignored.txt").write_text("a")
    (head / in_repo_path / "ignored.txt").write_text("b")

    output_file = tmp_path / "out.json"

    # Act
    result = runner.invoke(
        compare,
        [
            "--base-path",
            str(base),
            "--head-path",
            str(head),
            "--in-repo-path",
            str(in_repo_path),
            "--output-file",
            str(output_file),
            "local",
        ],
    )

    # Assert
    assert result.exit_code == 0, result.stdout
    payload = json.loads(output_file.read_text())
    assert len(payload) == 1
    item = payload[0]
    assert item["path"] == str(in_repo_path / "asset.json")
    assert item["autoresolve"] is False
    assert "1 files changed" in item["body"]


@pytest.mark.parametrize(
    ("min_rows", "enough_rows"),
    [
        # Both frames have 5 rows: a threshold of 5 passes, 6 gates the metrics out.
        (5, True),
        (6, False),
    ],
)
def test_local_data_metrics_gated_by_row_count(
    tmp_path: Path, min_rows: int, enough_rows: bool
) -> None:
    # Arrange
    base = _make_repo(tmp_path, "base", {})
    head = _make_repo(tmp_path, "head", {})
    in_repo_path = Path("assets/freeze")
    (base / in_repo_path).mkdir(parents=True)
    (head / in_repo_path).mkdir(parents=True)

    base_freeze = tmp_path / "base_freeze"
    head_freeze = tmp_path / "head_freeze"
    base_freeze.mkdir()
    head_freeze.mkdir()
    pl.DataFrame({"a": list(range(5)), "b": [0, 1, 2, 3, 4]}).write_parquet(
        str(base_freeze / "df.parquet"), metadata={"primary_key": json.dumps(["a"])}
    )
    pl.DataFrame({"a": list(range(5)), "b": [0, 1, 2, 3, 99]}).write_parquet(
        str(head_freeze / "df.parquet"), metadata={"primary_key": json.dumps(["a"])}
    )
    _write_pointer(base / in_repo_path / "asset.json", base_freeze)
    _write_pointer(head / in_repo_path / "asset.json", head_freeze)

    output_file = tmp_path / "out.json"

    # Act
    result = runner.invoke(
        compare,
        [
            "--base-path",
            str(base),
            "--head-path",
            str(head),
            "--in-repo-path",
            str(in_repo_path),
            "--output-file",
            str(output_file),
            "--data-metric",
            "Mean",
            "local",
            "--data-metrics-min-rows",
            str(min_rows),
        ],
    )

    # Assert: metrics are only shown when the row count clears the threshold.
    assert result.exit_code == 0, result.stdout
    body = json.loads(output_file.read_text())[0]["body"]
    assert ("Data Inspection" in body) == enough_rows


def test_local_no_pointer_diffs_yields_empty_output(tmp_path: Path) -> None:
    # Arrange
    base = _make_repo(tmp_path, "base", {})
    head = _make_repo(tmp_path, "head", {})
    in_repo_path = Path("assets/freeze")
    (base / in_repo_path).mkdir(parents=True)
    (head / in_repo_path).mkdir(parents=True)

    # Identical pointers (same freeze dir contents) → no diff entry.
    freeze_dir = tmp_path / "freeze"
    freeze_dir.mkdir()
    (freeze_dir / "v.txt").write_text("ok")
    _write_pointer(base / in_repo_path / "asset.json", freeze_dir)
    _write_pointer(head / in_repo_path / "asset.json", freeze_dir)

    output_file = tmp_path / "out.json"

    # Act
    result = runner.invoke(
        compare,
        [
            "--base-path",
            str(base),
            "--head-path",
            str(head),
            "--in-repo-path",
            str(in_repo_path),
            "--output-file",
            str(output_file),
            "local",
        ],
    )

    # Assert: identical pointers are treated as same-files by Dircmp, so they don't
    # show up at all in the diff and the JSON list is empty.
    assert result.exit_code == 0, result.stdout
    assert json.loads(output_file.read_text()) == []


# --------------------------------------- S3 ----------------------------------------- #


def test_local_diffs_s3_pointer_targets(tmp_path: Path, s3_tmp_path: UPath) -> None:
    # Arrange: Pointer JSONs in the repo, but the freeze dirs they reference live in S3.
    base = _make_repo(tmp_path, "base", {})
    head = _make_repo(tmp_path, "head", {})
    in_repo_path = Path("assets/freeze")
    (base / in_repo_path).mkdir(parents=True)
    (head / in_repo_path).mkdir(parents=True)

    base_freeze = s3_tmp_path / "base"
    head_freeze = s3_tmp_path / "head"
    (base_freeze / "value.txt").write_text("old")
    (head_freeze / "value.txt").write_text("new")

    _write_pointer(base / in_repo_path / "asset.json", base_freeze)
    _write_pointer(head / in_repo_path / "asset.json", head_freeze)

    output_file = tmp_path / "out.json"

    # Act
    result = runner.invoke(
        compare,
        [
            "--base-path",
            str(base),
            "--head-path",
            str(head),
            "--in-repo-path",
            str(in_repo_path),
            "--output-file",
            str(output_file),
            "local",
        ],
    )

    # Assert
    assert result.exit_code == 0, result.stdout
    payload = json.loads(output_file.read_text())
    assert len(payload) == 1
    item = payload[0]
    assert item["path"] == str(in_repo_path / "asset.json")
    assert item["autoresolve"] is False
    assert "1 files changed" in item["body"]


def test_local_s3_pointer_equal_yields_empty_output(
    tmp_path: Path, s3_tmp_path: UPath
) -> None:
    # Arrange: Both pointers reference the same S3 directory.
    base = _make_repo(tmp_path, "base", {})
    head = _make_repo(tmp_path, "head", {})
    in_repo_path = Path("assets/freeze")
    (base / in_repo_path).mkdir(parents=True)
    (head / in_repo_path).mkdir(parents=True)

    s3_freeze = s3_tmp_path / "shared"
    (s3_freeze / "v.txt").write_text("ok")

    _write_pointer(base / in_repo_path / "asset.json", s3_freeze)
    _write_pointer(head / in_repo_path / "asset.json", s3_freeze)

    output_file = tmp_path / "out.json"

    # Act
    result = runner.invoke(
        compare,
        [
            "--base-path",
            str(base),
            "--head-path",
            str(head),
            "--in-repo-path",
            str(in_repo_path),
            "--output-file",
            str(output_file),
            "local",
        ],
    )

    # Assert: identical pointer JSONs are filtered as same-files by Dircmp at the
    # in-repo level, so nothing reaches the S3 directory comparison path.
    assert result.exit_code == 0, result.stdout
    assert json.loads(output_file.read_text()) == []


def test_local_s3_pointer_distinct_dirs_with_equal_content(
    tmp_path: Path, s3_tmp_path: UPath
) -> None:
    # Arrange: pointer files differ (they reference distinct S3 dirs), but the
    # backing S3 directories contain byte-equal files. The pointer-level diff
    # forwards to compare_directories, which should then report no diff.
    base = _make_repo(tmp_path, "base", {})
    head = _make_repo(tmp_path, "head", {})
    in_repo_path = Path("assets/freeze")
    (base / in_repo_path).mkdir(parents=True)
    (head / in_repo_path).mkdir(parents=True)

    base_freeze = s3_tmp_path / "base"
    head_freeze = s3_tmp_path / "head"
    (base_freeze / "v.txt").write_text("ok")
    (head_freeze / "v.txt").write_text("ok")

    _write_pointer(base / in_repo_path / "asset.json", base_freeze)
    _write_pointer(head / in_repo_path / "asset.json", head_freeze)

    output_file = tmp_path / "out.json"

    # Act
    result = runner.invoke(
        compare,
        [
            "--base-path",
            str(base),
            "--head-path",
            str(head),
            "--in-repo-path",
            str(in_repo_path),
            "--output-file",
            str(output_file),
            "local",
        ],
    )

    # Assert
    assert result.exit_code == 0, result.stdout
    payload = json.loads(output_file.read_text())
    assert len(payload) == 1
    assert payload[0]["autoresolve"] is True
    assert payload[0]["body"] == "**No diff!**"


def test_local_s3_pointer_byte_diff_semantically_equal_parquet(
    tmp_path: Path, s3_tmp_path: UPath
) -> None:
    # Arrange: parquets that differ byte-wise but encode the same data — the
    # semantic comparison should reclassify them as unchanged, yielding "No diff!".
    base = _make_repo(tmp_path, "base", {})
    head = _make_repo(tmp_path, "head", {})
    in_repo_path = Path("assets/freeze")
    (base / in_repo_path).mkdir(parents=True)
    (head / in_repo_path).mkdir(parents=True)

    base_freeze = s3_tmp_path / "base"
    head_freeze = s3_tmp_path / "head"

    df = pl.DataFrame({"a": [1, 2], "b": [3, 4]})
    pl.DataFrame(df).write_parquet(
        str(base_freeze / "df.parquet"),
        metadata={"primary_key": json.dumps(["a"])},
    )
    pl.DataFrame(df).write_parquet(
        str(head_freeze / "df.parquet"),
        metadata={"primary_key": json.dumps(["a"]), "extra": "marker"},
    )

    _write_pointer(base / in_repo_path / "asset.json", base_freeze)
    _write_pointer(head / in_repo_path / "asset.json", head_freeze)

    output_file = tmp_path / "out.json"

    # Act
    result = runner.invoke(
        compare,
        [
            "--base-path",
            str(base),
            "--head-path",
            str(head),
            "--in-repo-path",
            str(in_repo_path),
            "--output-file",
            str(output_file),
            "local",
        ],
    )

    # Assert
    assert result.exit_code == 0, result.stdout
    payload = json.loads(output_file.read_text())
    assert len(payload) == 1
    assert payload[0]["autoresolve"] is True
    assert payload[0]["body"] == "**No diff!**"


# ---------------------------- TEST-LOCAL ASSET STORAGE ------------------------------ #


def test_in_repo_test_local_diffs_scattered_parquets(tmp_path: Path) -> None:
    # Arrange: assets scattered under per-test `_expectation/` dirs in both repos.
    base = _make_repo(tmp_path, "base", {})
    head = _make_repo(tmp_path, "head", {})

    scan_root = Path("tests")
    for repo in (base, head):
        (repo / scan_root / "a" / "_expectation").mkdir(parents=True)
        (repo / scan_root / "b" / "_expectation").mkdir(parents=True)

    # Same parquet under tests/a/_expectation -> no entry expected.
    same = pl.DataFrame({"a": [1, 2]})
    same.write_parquet(str(base / scan_root / "a" / "_expectation" / "same.parquet"))
    same.write_parquet(str(head / scan_root / "a" / "_expectation" / "same.parquet"))

    # Differing parquet under tests/b/_expectation -> shows up in output.
    pl.DataFrame({"a": [1, 2], "b": [3, 4]}).write_parquet(
        str(base / scan_root / "b" / "_expectation" / "changed.parquet"),
        metadata={"primary_key": json.dumps(["a"])},
    )
    pl.DataFrame({"a": [1, 2], "b": [3, 99]}).write_parquet(
        str(head / scan_root / "b" / "_expectation" / "changed.parquet"),
        metadata={"primary_key": json.dumps(["a"])},
    )

    # _expectation dir present only in head -> ignored entirely.
    (head / scan_root / "only_head" / "_expectation").mkdir(parents=True)
    pl.DataFrame({"a": [1]}).write_parquet(
        str(head / scan_root / "only_head" / "_expectation" / "new.parquet"),
    )

    output_file = tmp_path / "out.json"

    # Act
    result = runner.invoke(
        compare,
        [
            "--base-path",
            str(base),
            "--head-path",
            str(head),
            "--scan-root",
            str(scan_root),
            "--output-file",
            str(output_file),
            "in-repo",
        ],
    )

    # Assert
    assert result.exit_code == 0, result.stdout
    payload = json.loads(output_file.read_text())
    assert len(payload) == 1
    item = payload[0]
    assert item["path"] == str(scan_root / "b" / "_expectation" / "changed.parquet")
    assert item["autoresolve"] is False


def test_local_test_local_diffs_pointer_jsons(tmp_path: Path) -> None:
    # Arrange: pointer JSONs scattered under per-test `_expectation/` dirs.
    base = _make_repo(tmp_path, "base", {})
    head = _make_repo(tmp_path, "head", {})

    scan_root = Path("tests")
    (base / scan_root / "a" / "_expectation").mkdir(parents=True)
    (head / scan_root / "a" / "_expectation").mkdir(parents=True)

    base_freeze = tmp_path / "base_freeze"
    head_freeze = tmp_path / "head_freeze"
    base_freeze.mkdir()
    head_freeze.mkdir()
    (base_freeze / "value.txt").write_text("old")
    (head_freeze / "value.txt").write_text("new")

    _write_pointer(base / scan_root / "a" / "_expectation" / "asset.json", base_freeze)
    _write_pointer(head / scan_root / "a" / "_expectation" / "asset.json", head_freeze)

    output_file = tmp_path / "out.json"

    # Act
    result = runner.invoke(
        compare,
        [
            "--base-path",
            str(base),
            "--head-path",
            str(head),
            "--scan-root",
            str(scan_root),
            "--output-file",
            str(output_file),
            "local",
        ],
    )

    # Assert
    assert result.exit_code == 0, result.stdout
    payload = json.loads(output_file.read_text())
    assert len(payload) == 1
    item = payload[0]
    assert item["path"] == str(scan_root / "a" / "_expectation" / "asset.json")
    assert item["autoresolve"] is False
    assert "1 files changed" in item["body"]


def test_test_local_scan_root_missing_on_one_side(tmp_path: Path) -> None:
    # Arrange: scan_root exists in head but not in base. With no common
    # `_expectation` dirs, no diffs should be produced.
    base = _make_repo(tmp_path, "base", {})
    head = _make_repo(tmp_path, "head", {})

    scan_root = Path("tests")
    (head / scan_root / "a" / "_expectation").mkdir(parents=True)
    pl.DataFrame({"a": [1]}).write_parquet(
        str(head / scan_root / "a" / "_expectation" / "x.parquet"),
    )

    output_file = tmp_path / "out.json"

    # Act
    result = runner.invoke(
        compare,
        [
            "--base-path",
            str(base),
            "--head-path",
            str(head),
            "--scan-root",
            str(scan_root),
            "--output-file",
            str(output_file),
            "in-repo",
        ],
    )

    # Assert
    assert result.exit_code == 0, result.stdout
    assert json.loads(output_file.read_text()) == []


def test_test_local_custom_subdir(tmp_path: Path) -> None:
    # Arrange: use a non-default subdir name.
    base = _make_repo(tmp_path, "base", {})
    head = _make_repo(tmp_path, "head", {})

    scan_root = Path("tests")
    (base / scan_root / "a" / "snapshots").mkdir(parents=True)
    (head / scan_root / "a" / "snapshots").mkdir(parents=True)

    pl.DataFrame({"a": [1]}).write_parquet(
        str(base / scan_root / "a" / "snapshots" / "x.parquet"),
    )
    pl.DataFrame({"a": [2]}).write_parquet(
        str(head / scan_root / "a" / "snapshots" / "x.parquet"),
    )

    output_file = tmp_path / "out.json"

    # Act
    result = runner.invoke(
        compare,
        [
            "--base-path",
            str(base),
            "--head-path",
            str(head),
            "--scan-root",
            str(scan_root),
            "--subdir",
            "snapshots",
            "--output-file",
            str(output_file),
            "in-repo",
        ],
    )

    # Assert
    assert result.exit_code == 0, result.stdout
    payload = json.loads(output_file.read_text())
    assert len(payload) == 1
    assert payload[0]["path"] == str(scan_root / "a" / "snapshots" / "x.parquet")


@pytest.mark.parametrize("mode", ["in-repo", "local"])
@pytest.mark.parametrize("decimals", [None, 0, 2, -1])
def test_percentage_decimals(tmp_path: Path, mode: str, decimals: int | None) -> None:
    base = _make_repo(tmp_path, "base", {})
    head = _make_repo(tmp_path, "head", {})
    for repo, values in [(base, [1, 2, 3]), (head, [1, 2, 9])]:
        assets = repo / "assets"
        assets.mkdir()
        frame = pl.DataFrame({"id": [1, 2, 3], "value": values})
        frame.write_parquet(
            assets / "frame.parquet",
            metadata={"primary_key": json.dumps(["id"])},
        )
        if mode == "local":
            _write_pointer(assets / "pointer.json", assets)

    output = tmp_path / "output.json"
    args = [
        "--base-path",
        str(base),
        "--head-path",
        str(head),
        "--in-repo-path",
        "assets",
        "--output-file",
        str(output),
    ]
    if decimals is not None:
        args += ["--percentage-decimals", str(decimals)]
    result = runner.invoke(compare, [*args, mode])
    if decimals == -1:
        assert result.exit_code == 2
        return
    assert result.exit_code == 0, result.output
    precision = 4 if decimals is None else decimals
    assert f"{100 / 3:.{precision}f}%" in output.read_text()
