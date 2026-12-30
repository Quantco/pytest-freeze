# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from __future__ import annotations

import subprocess
from pathlib import Path


def git(
    *args: str, cwd: Path | None = None, stdin: str | None = None
) -> subprocess.CompletedProcess[str]:
    """Run a git command, raising on failure and capturing output."""
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        input=stdin,
        check=True,
        capture_output=True,
        text=True,
    )


def repo_root(cwd: Path | None = None) -> Path:
    """Return the absolute path to the root of the current git repository."""
    return Path(git("rev-parse", "--show-toplevel", cwd=cwd).stdout.strip())


_LFS_POINTER_PREFIX = "version https://git-lfs.github.com/"


def read_file_from_ref(ref: str, path: str) -> str:
    """Read a file's contents from a specific git ref.

    git-LFS-tracked files are smudged from their pointer to the actual content.

    Raises:
        FileNotFoundError: If the path does not exist at the ref.
        subprocess.CalledProcessError: If the ref is invalid or a Git/LFS lookup fails.
    """
    entry = git("--literal-pathspecs", "ls-tree", "--full-tree", ref, "--", path).stdout
    if not entry:
        raise FileNotFoundError(f"{path!r} does not exist at Git ref {ref!r}")

    content = git("show", f"{ref}:{path}").stdout
    if content.startswith(_LFS_POINTER_PREFIX):
        content = git("lfs", "smudge", "--", path, stdin=content).stdout
    return content
