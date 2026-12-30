# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from tqdm import tqdm
from upath import UPath

from pytest_freeze._context.asset_storage import validate_subdir
from pytest_freeze.cli.app import cli
from pytest_freeze.cli.prune._prune import (
    collect_reachable_freeze_paths,
    delete_freeze_path,
    format_size_mib,
    freeze_path_size_mib,
    list_existing_freeze_paths,
)


@cli.command()
def prune(
    assets_root: Annotated[
        str,
        typer.Option(
            help="Location of the actual stored assets: a local directory "
            "(LocalFreezeContext) or an s3://bucket/path URI (S3FreezeContext).",
        ),
    ],
    in_repo_path: Annotated[
        Path | None,
        typer.Option(
            help=(
                "Path within the repo where assets are stored "
                "(use with `CentralAssetStorage`). Mutually exclusive with --scan-root."
            ),
        ),
    ] = None,
    scan_root: Annotated[
        Path | None,
        typer.Option(
            help=(
                "Repo-relative root to scan for per-test asset subdirectories "
                "(named by --subdir, use with `TestLocalAssetStorage`). Mutually "
                "exclusive with --in-repo-path."
            ),
        ),
    ] = None,
    subdir: Annotated[
        str,
        typer.Option(
            help=(
                "Name of the per-test asset subdirectory to scan for "
                "(only use with --scan-root)."
            ),
        ),
    ] = "_expectation",
    dry_run: Annotated[
        bool,
        typer.Option(
            help="Report which assets would be deleted without deleting them "
            "(default). Use --no-dry-run to actually delete.",
        ),
    ] = True,
) -> None:
    """Prune unreachable freeze assets from a pointer-based freeze context.

    Fetches ``origin`` and scans all of its branches (no tags) for pointer files, then
    deletes assets that are not reached by any pointer file from any of these branches.
    Local branches that are not pushed to ``origin`` and branches of other remotes are
    not scanned, so assets referenced only there are deleted as well.
    """
    if (in_repo_path is None) == (scan_root is None):
        raise typer.BadParameter(
            "Exactly one of --in-repo-path or --scan-root must be set."
        )

    if scan_root is not None:
        try:
            validate_subdir(subdir)
        except ValueError as e:
            raise typer.BadParameter(str(e), param_hint="--subdir") from e

    typer.echo("Listing existing assets...")
    existing = list_existing_freeze_paths(UPath(assets_root))
    typer.echo("Collecting reachable assets...")
    reachable = collect_reachable_freeze_paths(
        in_repo_path=in_repo_path,
        scan_root=scan_root,
        subdir=subdir,
    )
    unreachable = existing - reachable

    if not unreachable:
        typer.echo("No unreachable assets found.")
        return

    typer.echo(f"Found {len(unreachable)} unreachable asset(s):")
    total_size = 0.0
    for freeze_path in sorted(unreachable):
        size = freeze_path_size_mib(freeze_path)
        total_size += size
        typer.echo(f"  {freeze_path} ({format_size_mib(size)})")
    typer.echo(f"Total size of unreachable assets: {format_size_mib(total_size)}")

    if existing and unreachable == existing:
        typer.echo(
            f"All {len(existing)} assets under {assets_root} are unreachable, so "
            "pruning would delete every asset. This can mean that --assets-root, "
            "--in-repo-path or --scan-root is misconfigured. To prevent data loss, "
            "no assets will be deleted. If this is expected, delete the assets "
            "manually.",
            err=True,
        )
        raise typer.Exit(code=1)

    if dry_run:
        typer.echo("\nDry run: no assets deleted. Use --no-dry-run to delete.")
        return

    for freeze_path in tqdm(sorted(unreachable), desc="Deleting assets"):
        delete_freeze_path(freeze_path)
    typer.echo(
        f"\nDeleted {len(unreachable)} asset(s) with a total size of "
        f"{format_size_mib(total_size)}."
    )
