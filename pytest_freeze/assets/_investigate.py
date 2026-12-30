# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from __future__ import annotations

from dataclasses import dataclass

from upath import UPath

from pytest_freeze._context._base import AssetPointer, FreezeContext
from pytest_freeze._context._pointer_base import PointerBasedFreezeContext
from pytest_freeze._git import read_file_from_ref, repo_root


@dataclass(frozen=True)
class FreezeAssetPaths:
    """The freeze paths of an asset on the base branch and in the working tree.

    Attributes:
        base: The freeze path referenced by the pointer file as it exists on the base
            branch, or ``None`` if no pointer file exists there.
        current: The freeze path referenced by the pointer file in the current working
            tree, or ``None`` if no pointer file exists.
    """

    base: UPath | None
    current: UPath | None


def freeze_asset_paths(
    test_id: str,
    context: FreezeContext,
    *,
    asset_key: str | None = None,
    base_branch: str = "main",
) -> FreezeAssetPaths:
    """Resolve the freeze paths of a freeze test's assets outside of a pytest run.

    This helper supports manual investigations: it returns the
    freeze paths of the assets produced by a freeze test both on a base branch (e.g.
    ``main``) and in the current working tree, so they can be loaded and compared
    without manually inspecting the pointer files.

    Only pointer-based contexts ([`LocalFreezeContext`][pytest_freeze.LocalFreezeContext]
    and [`S3FreezeContext`][pytest_freeze.S3FreezeContext]) are supported, as in-repo
    assets do not use pointer files.

    Run this helper from within the Git repository containing the pointer files.
    The current path comes from the regular working-tree pointer, including any
    uncommitted changes; pending ``.json.new`` candidate pointers are ignored.
    The helper resolves paths without loading or comparing the stored assets.

    Args:
        test_id: The ID of the freeze test whose assets to resolve.
        context: The pointer-based freeze context the assets are stored in. This must be
            the same context that is registered in ``pytest_freeze_configure``.
        asset_key: An optional key identifying the specific asset within the test.
        base_branch: The git ref to read the base pointer file from. Defaults to
            ``"main"``. Any ref accepted by ``git show`` works (branch, tag, or SHA).

    Returns:
        A [`FreezeAssetPaths`][pytest_freeze.assets.FreezeAssetPaths] with the ``base``
        and ``current`` freeze paths. Each is ``None`` if no pointer file exists on the
        respective side.

    Raises:
        TypeError: If ``context`` is not a pointer-based context.
        ValueError: If a pointer file references a path that is not on the file
            system of the context's assets root.
        subprocess.CalledProcessError: If the base ref is invalid or a Git/LFS
            lookup fails.
    """
    if not isinstance(context, PointerBasedFreezeContext):
        raise TypeError(
            "freeze_asset_paths only supports pointer-based contexts "
            "(LocalFreezeContext, S3FreezeContext); in-repo assets do not use pointer "
            f"files. Got {type(context).__name__}."
        )

    # The current freeze path is read directly from the working-tree pointer file.
    current = context.freeze_path(test_id, asset_key)

    # The base freeze path is read from the pointer file as it exists on the base
    # branch. Resolve the pointer path relative to the repo root so it can be addressed
    # as a git pathspec.
    pointer_path = context._pointer_path(test_id, asset_key)
    rel_pointer_path = pointer_path.resolve().relative_to(repo_root()).as_posix()
    try:
        content = read_file_from_ref(base_branch, rel_pointer_path)
    except FileNotFoundError:
        # The pointer file does not exist on the base branch.
        base: UPath | None = None
    else:
        base = context._resolve_pointer(
            AssetPointer.parse(content), f"{base_branch}:{rel_pointer_path}"
        )

    return FreezeAssetPaths(base=base, current=current)
