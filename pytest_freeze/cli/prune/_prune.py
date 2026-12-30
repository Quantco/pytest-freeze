# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from __future__ import annotations

from pathlib import Path, PurePosixPath
from typing import cast

import typer
from tqdm import tqdm
from upath import UPath

from pytest_freeze._context._base import AssetPointer
from pytest_freeze._context._pointer_base import JSON_NEW_SUFFIX, JSON_SUFFIX
from pytest_freeze._context.asset_storage import validate_subdir
from pytest_freeze.cli.prune._git import (
    fetch_origin,
    lfs_available,
    list_files_at_ref,
    list_origin_branches,
    prefetch_lfs_at_ref,
    read_file_from_ref,
)


def list_existing_freeze_paths(assets_root: UPath) -> set[UPath]:
    """List all absolute freeze paths stored under the `assets_root`."""
    assets_root = assets_root.resolve()
    if not assets_root.exists():
        raise FileNotFoundError(f"Assets root does not exist: {assets_root}")
    return {path for path in assets_root.iterdir() if path.is_dir()}


def collect_reachable_freeze_paths(
    *,
    in_repo_path: Path | None,
    scan_root: Path | None,
    subdir: str,
) -> set[UPath]:
    """Collect absolute freeze paths referenced by pointers on any ``origin`` branch.

    Exactly one of ``in_repo_path`` (CentralAssetStorage) or ``scan_root``
    (TestLocalAssetStorage, whose pointers live in a ``subdir`` directory) selects
    where to look.
    """
    reachable: set[UPath] = set()

    if in_repo_path is not None:
        subtree = in_repo_path.as_posix()
        subdir_marker = None
    else:
        assert scan_root is not None
        validate_subdir(subdir)
        subtree = scan_root.as_posix()
        subdir_marker = subdir

    fetch_origin()
    for ref in tqdm(list_origin_branches(), desc="Iterating branches"):
        if lfs_available():
            prefetch_lfs_at_ref(ref, subtree)
        for file_path in list_files_at_ref(ref, subtree):
            # `git ls-tree` has no glob pathspec, so it can only narrow to the
            # subtree. We therefore filter to pointer files manually here.
            if not _is_pointer(file_path, subdir_marker):
                continue
            try:
                pointer = AssetPointer.parse(read_file_from_ref(ref, file_path))
            except (ValueError, KeyError, TypeError) as e:
                typer.echo(
                    f"Warning: skipping json file {file_path} at {ref} as it cannot be "
                    f"parsed as pointer file: {e!r}",
                    err=True,
                )
                continue
            reachable.add(pointer.freeze_path.resolve())
    return reachable


def _is_pointer(path: str, subdir_marker: str | None) -> bool:
    """Decide whether a repo-relative ``path`` is a pointer file."""
    if not path.endswith((JSON_SUFFIX, JSON_NEW_SUFFIX)):
        return False
    if subdir_marker is None:
        return True
    return PurePosixPath(path).parent.name == subdir_marker


def delete_freeze_path(path: UPath) -> None:
    """Delete a freeze asset by recursively removing its directory."""
    path.fs.rm(path.path, recursive=True)


def freeze_path_size_mib(path: UPath) -> float:
    """Return the total size of a freeze asset directory in MiB."""
    total_bytes = cast(int, path.fs.du(path.path, total=True))
    return total_bytes / 1024**2


def format_size_mib(size_mib: float) -> str:
    """Format a size given in MiB, using GiB once it reaches 1 GiB."""
    if size_mib >= 1024:
        return f"{size_mib / 1024:.2f} GiB"
    return f"{size_mib:.2f} MiB"
