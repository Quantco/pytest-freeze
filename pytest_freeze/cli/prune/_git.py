# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from __future__ import annotations

import shutil
import subprocess

from pytest_freeze._git import _LFS_POINTER_PREFIX, git, read_file_from_ref

__all__ = [
    "_LFS_POINTER_PREFIX",
    "fetch_origin",
    "git",
    "lfs_available",
    "list_files_at_ref",
    "list_origin_branches",
    "prefetch_lfs_at_ref",
    "read_file_from_ref",
]


def fetch_origin() -> None:
    """Fetch ``origin`` branches into local refs."""
    git("fetch", "--no-tags", "--prune", "origin")


def list_origin_branches() -> list[str]:
    """List all ``origin`` branches."""
    result = git("for-each-ref", "--format=%(refname)", "refs/remotes/origin")
    return [line for line in result.stdout.strip().split("\n") if line]


def list_files_at_ref(ref: str, subtree: str) -> list[str]:
    """List all files under ``subtree`` in the tree at ``ref`` (recursively).

    ``subtree`` is a repo-root-relative directory pathspec, use `.` for the
    whole tree. Paths are returned repo-relative with forward slashes.
    A ``subtree`` missing at ``ref`` yields an empty list, not an error, so it
    can be listed across branches where it may not exist.
    """
    # -z: NUL-separated output, safe for newlines in filenames.
    result = git(
        "ls-tree", "-r", "--name-only", "--full-tree", "-z", ref, "--", subtree
    )
    return [line for line in result.stdout.split("\0") if line]


def lfs_available() -> bool:
    """Whether git-lfs is available as an executable or command."""
    if shutil.which("git-lfs") is not None:
        return True
    try:
        git("lfs", "version")
    except subprocess.CalledProcessError:
        return False
    return True


def prefetch_lfs_at_ref(ref: str, subtree: str) -> None:
    """Fetch git-LFS objects for ``subtree`` at ``ref`` into the local cache."""
    # Omit "-I" to fetch the whole tree, "-I ." matches nothing.
    include = [] if subtree == "." else ["-I", subtree]
    git("lfs", "fetch", "origin", ref, *include)
