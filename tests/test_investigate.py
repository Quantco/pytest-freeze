# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from upath import UPath

import pytest_freeze._git as git_utils
from pytest_freeze import (
    CentralAssetStorage,
    InRepoFreezeContext,
    LocalFreezeContext,
    S3FreezeContext,
)
from pytest_freeze._context._base import AssetPointer
from pytest_freeze._context._pointer_base import PointerBasedFreezeContext
from pytest_freeze._git import git
from pytest_freeze._testing import commit, init_repo_with_origin
from pytest_freeze.assets import FreezeAssetPaths, freeze_asset_paths


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A git repo checked out on ``main`` with the working dir set to its root."""
    repo = init_repo_with_origin(tmp_path)
    (repo / "README.md").write_text("initial\n")
    commit(repo, "Initial commit")
    monkeypatch.chdir(repo)
    return repo


def _context(repo: Path) -> LocalFreezeContext:
    """A pointer-based context storing pointer files inside the repo."""
    return LocalFreezeContext(
        "local",
        storage=CentralAssetStorage(path=repo / "pointers"),
        local_path=repo / "data",
    )


def _write_pointer(
    context: PointerBasedFreezeContext,
    test_id: str,
    freeze_path: str,
    asset_key: str | None = None,
) -> None:
    AssetPointer.make_new(
        context_name=context.name, freeze_path=UPath(freeze_path)
    ).write(context._pointer_path(test_id, asset_key))


def test_resolves_base_and_current(repo: Path) -> None:
    context = _context(repo)

    # Commit a pointer on `main`.
    _write_pointer(context, "my_test", str(repo / "data" / "base"))
    commit(repo, "Add pointer")

    # Change the pointer on a feature branch (working tree).
    git("checkout", "-b", "feature", cwd=repo)
    _write_pointer(context, "my_test", str(repo / "data" / "current"))

    paths = freeze_asset_paths("my_test", context)

    assert paths == FreezeAssetPaths(
        base=UPath(repo / "data" / "base"),
        current=UPath(repo / "data" / "current"),
    )


def test_base_none_when_pointer_absent_on_base(repo: Path) -> None:
    context = _context(repo)

    # Pointer only exists in the working tree, never committed to `main`.
    _write_pointer(context, "my_test", str(repo / "data" / "current"))

    paths = freeze_asset_paths("my_test", context)

    assert paths.base is None
    assert paths.current == UPath(repo / "data" / "current")


def test_current_none_when_pointer_absent_in_worktree(repo: Path) -> None:
    context = _context(repo)

    # Commit a pointer on `main`, then remove it from the working tree.
    _write_pointer(context, "my_test", str(repo / "data" / "base"))
    commit(repo, "Add pointer")
    context._pointer_path("my_test").unlink()

    paths = freeze_asset_paths("my_test", context)

    assert paths.base == UPath(repo / "data" / "base")
    assert paths.current is None


def test_custom_base_branch(repo: Path) -> None:
    context = _context(repo)

    # Put a pointer on a `develop` branch.
    git("checkout", "-b", "develop", cwd=repo)
    _write_pointer(context, "my_test", str(repo / "data" / "develop"))
    commit(repo, "Add pointer on develop")

    git("checkout", "main", cwd=repo)

    paths = freeze_asset_paths("my_test", context, base_branch="develop")

    assert paths.base == UPath(repo / "data" / "develop")


def test_asset_key(repo: Path) -> None:
    context = _context(repo)

    _write_pointer(context, "my_test", str(repo / "data" / "default"))
    _write_pointer(context, "my_test", str(repo / "data" / "keyed"), asset_key="key1")
    commit(repo, "Add pointers")

    paths = freeze_asset_paths("my_test", context, asset_key="key1")

    assert paths.base == UPath(repo / "data" / "keyed")
    assert paths.current == UPath(repo / "data" / "keyed")


def test_storage_options_applied_to_base_and_current(repo: Path) -> None:
    # Pointer files only store the path, so the endpoint configured on the S3 path
    # must be applied when resolving both sides.
    endpoint_url = "http://s3.example.com"
    context = S3FreezeContext(
        "s3",
        storage=CentralAssetStorage(path=repo / "pointers"),
        s3_path=UPath("s3://bucket/assets", endpoint_url=endpoint_url),
    )
    _write_pointer(context, "my_test", "s3://bucket/assets/base")
    commit(repo, "Add pointer")

    paths = freeze_asset_paths("my_test", context)

    assert paths.base is not None and paths.current is not None
    assert paths.base.storage_options["endpoint_url"] == endpoint_url
    assert paths.current.storage_options["endpoint_url"] == endpoint_url


def test_rejects_non_pointer_context(repo: Path) -> None:
    context = InRepoFreezeContext(
        "in-repo", storage=CentralAssetStorage(path=repo / "assets")
    )

    with pytest.raises(TypeError, match="pointer-based"):
        freeze_asset_paths("my_test", context)


def test_invalid_base_ref_raises(repo: Path) -> None:
    with pytest.raises(subprocess.CalledProcessError):
        freeze_asset_paths("my_test", _context(repo), base_branch="missing-branch")


@pytest.mark.parametrize("failing_command", ["show", "lfs"])
def test_base_read_failure_propagates(
    repo: Path, monkeypatch: pytest.MonkeyPatch, failing_command: str
) -> None:
    context = _context(repo)
    _write_pointer(context, "my_test", str(repo / "data" / "base"))
    commit(repo, "Add pointer")
    error = subprocess.CalledProcessError(128, ["git", failing_command])

    def failing_git(
        *args: str, cwd: Path | None = None, stdin: str | None = None
    ) -> subprocess.CompletedProcess[str]:
        if args[0] == failing_command:
            raise error
        if args[0] == "show":
            return subprocess.CompletedProcess(
                args, 0, stdout="version https://git-lfs.github.com/spec/v1\n"
            )
        return git(*args, cwd=cwd, stdin=stdin)

    monkeypatch.setattr(git_utils, "git", failing_git)

    with pytest.raises(subprocess.CalledProcessError) as exc_info:
        freeze_asset_paths("my_test", context)
    assert exc_info.value is error
