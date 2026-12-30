# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

import shutil
from pathlib import Path
from typing import Annotated

import typer

from pytest_freeze._context._base import NEW_ASSET_SUFFIX
from pytest_freeze.cli.app import cli


@cli.command()
def update(
    path: Annotated[
        Path | None,
        typer.Argument(
            exists=True,
            file_okay=False,
            help="The directory where freeze assets are stored.",
            show_default="current working directory",
        ),
    ] = None,
) -> None:
    """Update freeze files by replacing old freeze files with new ones."""
    if path is None:
        path = Path.cwd()

    for new_item in path.rglob(f"*{NEW_ASSET_SUFFIX}"):
        old_item = new_item.with_suffix("")
        if old_item.exists():
            if old_item.is_dir():
                shutil.rmtree(old_item)
            else:
                old_item.unlink()
        new_item.rename(old_item)
        typer.echo(f"Updated {old_item}")
