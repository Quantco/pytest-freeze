# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from typer.testing import CliRunner

from pytest_freeze.cli import cli

runner = CliRunner()


def test_version_flag() -> None:
    result = runner.invoke(cli, ["--version"])
    assert result.exit_code == 0
    assert "pytest-freeze" in result.stdout
