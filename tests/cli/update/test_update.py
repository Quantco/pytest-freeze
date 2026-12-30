# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from pathlib import Path

import pytest
from typer.testing import CliRunner

from pytest_freeze.cli import cli

runner = CliRunner()


def test_update_replaces_with_new_files(tmp_path: Path) -> None:
    # Arrange
    (tmp_path / "value.txt").write_text("old")
    (tmp_path / "value.txt.new").write_text("new")

    # Act
    result = runner.invoke(cli, ["update", str(tmp_path)])

    # Assert
    assert result.exit_code == 0
    assert (tmp_path / "value.txt").read_text() == "new"
    assert not (tmp_path / "value.txt.new").exists()
    assert "Updated" in result.stdout


def test_update_creates_file_if_not_exists(tmp_path: Path) -> None:
    # Arrange
    (tmp_path / "value.txt.new").write_text("new")

    # Act
    result = runner.invoke(cli, ["update", str(tmp_path)])

    # Assert
    assert result.exit_code == 0
    assert (tmp_path / "value.txt").read_text() == "new"
    assert not (tmp_path / "value.txt.new").exists()


def test_update_replaces_new_directories(tmp_path: Path) -> None:
    # Arrange
    (tmp_path / "assetdir").mkdir()
    (tmp_path / "assetdir" / "file.txt").write_text("old")
    (tmp_path / "assetdir.new").mkdir()
    (tmp_path / "assetdir.new" / "file.txt").write_text("new")

    # Act
    result = runner.invoke(cli, ["update", str(tmp_path)])

    # Assert
    assert result.exit_code == 0
    assert (tmp_path / "assetdir" / "file.txt").read_text() == "new"
    assert not (tmp_path / "assetdir.new").exists()


def test_update_nested_new_files(tmp_path: Path) -> None:
    # Arrange
    subdir = tmp_path / "test_foo.py--test_bar"
    subdir.mkdir(parents=True)
    (subdir / "value.txt").write_text("old")
    (subdir / "value.txt.new").write_text("new")

    # Act
    result = runner.invoke(cli, ["update", str(tmp_path)])

    # Assert
    assert result.exit_code == 0
    assert (subdir / "value.txt").read_text() == "new"
    assert not (subdir / "value.txt.new").exists()


def test_update_default_path_is_cwd(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Arrange
    monkeypatch.chdir(tmp_path)
    (tmp_path / "value.txt.new").write_text("new")

    # Act
    result = runner.invoke(cli, ["update"])

    # Assert
    assert result.exit_code == 0
    assert (tmp_path / "value.txt").read_text() == "new"
