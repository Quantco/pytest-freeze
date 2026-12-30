# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

import subprocess
from pathlib import Path

import pytest

from pytest_freeze._testing import commit, init_repo_with_origin
from pytest_freeze.cli.prune import _git
from pytest_freeze.cli.prune._git import (
    _LFS_POINTER_PREFIX,
    fetch_origin,
    git,
    lfs_available,
    list_files_at_ref,
    list_origin_branches,
    prefetch_lfs_at_ref,
    read_file_from_ref,
)


def _commit_local_change(repo: Path) -> None:
    (repo / "change.txt").write_text("change")
    commit(repo, "Local change")


@pytest.fixture
def git_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Create a working clone of a bare ``origin`` with an initial commit pushed.

    Changes the process working directory into the clone, since the git helpers operate
    relative to the current working directory.
    """
    repo = init_repo_with_origin(tmp_path)

    (repo / "file1.txt").write_text("content1")
    (repo / "subdir").mkdir()
    (repo / "subdir" / "file2.txt").write_text("content2")
    commit(repo, "Initial commit")

    git("push", "origin", "main", cwd=repo)

    monkeypatch.chdir(repo)
    return repo


def test_fetch_origin_updates_remote_tracking_ref(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Arrange
    # A second clone pushes a branch that the first clone has never seen.
    upstream = init_repo_with_origin(tmp_path)
    (upstream / "file.txt").write_text("x")
    commit(upstream, "Initial")
    git("push", "origin", "main", cwd=upstream)

    origin = tmp_path / "origin.git"
    consumer = tmp_path / "consumer"
    git("clone", str(origin), str(consumer))

    # Push a new branch from upstream after the consumer was cloned.
    git("checkout", "-b", "later", cwd=upstream)
    (upstream / "file.txt").write_text("y")
    commit(upstream, "Later")
    git("push", "origin", "later", cwd=upstream)

    monkeypatch.chdir(consumer)
    assert "refs/remotes/origin/later" not in list_origin_branches()

    # Act
    fetch_origin()
    branches = list_origin_branches()

    # Assert
    assert "refs/remotes/origin/later" in branches


def test_fetch_origin_does_not_fetch_tags(git_repo: Path) -> None:
    # Arrange
    git("tag", "v1", cwd=git_repo)
    git("push", "origin", "v1", cwd=git_repo)

    # Act
    fetch_origin()

    # Assert
    assert not any("v1" in ref for ref in list_origin_branches())


def test_fetch_origin_prunes_deleted_branch(git_repo: Path) -> None:
    # Arrange
    git("checkout", "-b", "gone", cwd=git_repo)
    _commit_local_change(git_repo)
    git("push", "origin", "gone", cwd=git_repo)
    fetch_origin()
    assert "refs/remotes/origin/gone" in list_origin_branches()

    git("push", "origin", "--delete", "gone", cwd=git_repo)

    # Act
    fetch_origin()

    # Assert
    assert "refs/remotes/origin/gone" not in list_origin_branches()


def test_list_all_branches(git_repo: Path) -> None:
    # Arrange
    git("checkout", "-b", "feature-branch", cwd=git_repo)
    _commit_local_change(git_repo)
    git("push", "origin", "feature-branch", cwd=git_repo)

    # Act
    branches = list_origin_branches()

    # Assert
    assert set(branches) == {
        "refs/remotes/origin/main",
        "refs/remotes/origin/feature-branch",
    }


def test_list_all_branches_ignores_unpushed_local_branch(git_repo: Path) -> None:
    # Arrange
    git("checkout", "-b", "feature-branch", cwd=git_repo)
    _commit_local_change(git_repo)

    # Act
    branches = list_origin_branches()

    # Assert
    # The branch was never pushed, so it must not appear among origin's refs.
    assert not any("feature-branch" in branch for branch in branches)


def test_list_files_at_ref_lists_whole_tree(git_repo: Path) -> None:
    # Act
    files = list_files_at_ref("refs/remotes/origin/main", ".")

    # Assert
    assert "file1.txt" in files
    assert "subdir/file2.txt" in files
    assert len(files) == 2


def test_list_files_at_ref_prunes_to_prefix(git_repo: Path) -> None:
    # Act
    files = list_files_at_ref("refs/remotes/origin/main", "subdir")

    # Assert
    assert files == ["subdir/file2.txt"]


def test_list_files_at_ref_ignores_working_index(git_repo: Path) -> None:
    # Arrange
    (git_repo / "file3.txt").write_text("content3")
    git("add", ".", cwd=git_repo)

    # Act
    files = list_files_at_ref("refs/remotes/origin/main", ".")

    # Assert
    assert "file3.txt" not in files


def test_list_files_at_ref_nonexistent_subtree_returns_empty(git_repo: Path) -> None:
    # Act
    files = list_files_at_ref("refs/remotes/origin/main", "does-not-exist")

    # Assert
    assert files == []


def _lfs_local_cache_object_count(repo: Path) -> int:
    """Number of git-LFS objects present in ``repo``'s local cache."""
    objects_dir = repo / ".git" / "lfs" / "objects"
    return len([path for path in objects_dir.rglob("*") if path.is_file()])


@pytest.fixture
def lfs_consumer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A consumer clone of an origin holding LFS files on a separate branch."""
    # A producer pushes LFS-tracked files in two separate subtrees to the lfs branch.
    producer = init_repo_with_origin(tmp_path)
    git("checkout", "-b", "lfs", cwd=producer)
    git("lfs", "install", "--local", cwd=producer)
    git("lfs", "track", "*.bin", cwd=producer)
    (producer / "a").mkdir()
    (producer / "b").mkdir()
    (producer / "a" / "asset.bin").write_text("content a")
    (producer / "b" / "asset.bin").write_text("content b")
    commit(producer, "Add LFS-tracked files")
    git("push", "origin", "lfs", cwd=producer)

    # A consumer clone does not have the LFS objects locally.
    consumer = tmp_path / "consumer"
    git("clone", str(tmp_path / "origin.git"), str(consumer))
    monkeypatch.chdir(consumer)
    fetch_origin()
    assert _lfs_local_cache_object_count(consumer) == 0

    return consumer


def test_prefetch_lfs_at_ref(lfs_consumer: Path) -> None:
    # Act
    prefetch_lfs_at_ref("refs/remotes/origin/lfs", ".")

    # Assert
    assert _lfs_local_cache_object_count(lfs_consumer) == 2
    assert read_file_from_ref("refs/remotes/origin/lfs", "a/asset.bin") == "content a"
    assert read_file_from_ref("refs/remotes/origin/lfs", "b/asset.bin") == "content b"


def test_prefetch_lfs_at_ref_scopes_to_subtree(lfs_consumer: Path) -> None:
    # Act
    prefetch_lfs_at_ref("refs/remotes/origin/lfs", "a")

    # Assert
    assert _lfs_local_cache_object_count(lfs_consumer) == 1
    # Assert that both files can be read regardless of prefetch scope
    assert read_file_from_ref("refs/remotes/origin/lfs", "a/asset.bin") == "content a"
    assert read_file_from_ref("refs/remotes/origin/lfs", "b/asset.bin") == "content b"


def test_read_file_from_ref(git_repo: Path) -> None:
    # Act
    content = read_file_from_ref("refs/remotes/origin/main", "file1.txt")

    # Assert
    assert content == "content1"


def test_read_file_from_ref_subdir(git_repo: Path) -> None:
    # Act
    content = read_file_from_ref("refs/remotes/origin/main", "subdir/file2.txt")

    # Assert
    assert content == "content2"


def test_read_file_from_ref_nonexistent_raises(git_repo: Path) -> None:
    # Act / Assert
    with pytest.raises(FileNotFoundError, match="nonexistent.txt"):
        read_file_from_ref("refs/remotes/origin/main", "nonexistent.txt")


def test_read_file_from_ref_invalid_ref_raises(git_repo: Path) -> None:
    with pytest.raises(subprocess.CalledProcessError):
        read_file_from_ref("missing-branch", "nonexistent.txt")


def test_read_file_from_ref_smudges_lfs_pointer(git_repo: Path) -> None:
    # Arrange
    # Track a file with git-LFS so it is stored as a pointer stub in the tree.
    git("lfs", "install", "--local", cwd=git_repo)
    git("lfs", "track", "*.bin", cwd=git_repo)
    (git_repo / "asset.bin").write_text("lfs content")
    commit(git_repo, "Add LFS-tracked file")
    git("push", "origin", "main", cwd=git_repo)

    # The raw blob is the LFS pointer stub, not the content.
    raw = git("show", "refs/remotes/origin/main:asset.bin").stdout
    assert raw.startswith(_LFS_POINTER_PREFIX)

    # Act
    content = read_file_from_ref("refs/remotes/origin/main", "asset.bin")

    # Assert
    assert content == "lfs content"


def test_lfs_available_falls_back_to_git_lfs_command(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    monkeypatch.setattr(_git.shutil, "which", lambda _: None)

    # Act / Assert
    assert lfs_available() is True


def test_lfs_available_returns_false_when_git_lfs_command_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    def fail(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        raise subprocess.CalledProcessError(1, ["git", "lfs", "version"])

    monkeypatch.setattr(_git.shutil, "which", lambda _: None)
    monkeypatch.setattr(_git, "git", fail)

    # Act / Assert
    assert lfs_available() is False
