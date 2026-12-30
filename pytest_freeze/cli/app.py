# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from typing import Annotated

import typer

from pytest_freeze import __version__

cli = typer.Typer(add_completion=False)


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"pytest-freeze {__version__}")
        raise typer.Exit()


@cli.callback()
def main(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            callback=_version_callback,
            is_eager=True,
            help="Show version and exit.",
        ),
    ] = False,
) -> None:
    """Pytest-freeze command line interface."""
