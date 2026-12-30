# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from pathlib import Path

import pytest
from typer.testing import CliRunner
from upath import UPath

from pytest_freeze._testing import (
    commit_and_push,
    init_repo_with_origin,
    write_pointer,
)
from pytest_freeze.cli import cli
from pytest_freeze.cli.prune._git import git
from pytest_freeze.cli.prune._prune import delete_freeze_path

runner = CliRunner()


@pytest.fixture
def assets_root(request: pytest.FixtureRequest, tmp_path: Path) -> UPath:
    """Create an assets root with three assets.

    Parametrize indirectly with ``"local"`` (default) or ``"s3"`` to choose the
    storage backend; the ``"s3"`` backend is served by the moto fixtures.
    """
    backend = getattr(request, "param", "local")
    if backend == "s3":
        assets_root = request.getfixturevalue("s3_tmp_path") / "assets_root"
    else:
        assets_root = UPath(tmp_path) / "assets_root"

    for name, content in (
        ("uuid-1", "asset 1"),
        ("uuid-2", "asset 2"),
        ("uuid-orphan", "orphan"),
    ):
        (assets_root / name).mkdir(parents=True)
        (assets_root / name / "data.txt").write_text(content)
    return assets_root


@pytest.fixture
def central_assets_repo(
    tmp_path: Path, assets_root: UPath, monkeypatch: pytest.MonkeyPatch
) -> Path:
    """Git repo with central pointer files referencing the assets root."""
    repo = init_repo_with_origin(tmp_path)

    pointers = repo / "pointers"
    pointers.mkdir()
    write_pointer(
        pointers / "one.json", context="ctx1", freeze_path=str(assets_root / "uuid-1")
    )
    write_pointer(
        repo / "irrelevant.json",
        context="ctx1",
        freeze_path=str(assets_root / "uuid-orphan"),
    )
    commit_and_push(repo, "Initial")

    git("checkout", "-b", "feature", cwd=repo)
    write_pointer(
        pointers / "two.json", context="ctx1", freeze_path=str(assets_root / "uuid-2")
    )
    commit_and_push(repo, "Add another asset", ref="feature")
    git("checkout", "-", cwd=repo)

    git("checkout", "-b", "deleted-branch", cwd=repo)
    write_pointer(
        pointers / "orphan.json",
        context="ctx1",
        freeze_path=str(assets_root / "uuid-orphan"),
    )
    commit_and_push(repo, "Add orphan asset", ref="deleted-branch")
    git("checkout", "-", cwd=repo)
    git("push", "origin", "--delete", "deleted-branch", cwd=repo)

    monkeypatch.chdir(repo)
    return repo


@pytest.fixture
def local_assets_repo(
    tmp_path: Path, assets_root: UPath, monkeypatch: pytest.MonkeyPatch
) -> Path:
    """Git repo with test-local pointer files in ``_expectation`` dirs."""
    repo = init_repo_with_origin(tmp_path)

    one_dir = repo / "tests" / "one" / "freeze_assets"
    one_dir.mkdir(parents=True)
    write_pointer(
        one_dir / "one.json",
        context="ctx1",
        freeze_path=str(assets_root / "uuid-1"),
    )
    (one_dir / "wrong_subdir").mkdir(parents=True)
    write_pointer(
        one_dir / "wrong_subdir" / "irrelevant.json",
        context="ctx1",
        freeze_path=str(assets_root / "uuid-orphan"),
    )
    commit_and_push(repo, "Initial")

    git("checkout", "-b", "feature", cwd=repo)
    two_dir = repo / "tests" / "two" / "freeze_assets"
    two_dir.mkdir(parents=True)
    write_pointer(
        two_dir / "two.json",
        context="ctx1",
        freeze_path=str(assets_root / "uuid-2"),
    )
    commit_and_push(repo, "Add another asset", ref="feature")
    git("checkout", "-", cwd=repo)

    git("checkout", "-b", "deleted-branch", cwd=repo)
    write_pointer(
        two_dir / "orphan.json",
        context="ctx1",
        freeze_path=str(assets_root / "uuid-orphan"),
    )
    commit_and_push(repo, "Add orphan asset", ref="deleted-branch")
    git("checkout", "-", cwd=repo)
    git("push", "origin", "--delete", "deleted-branch", cwd=repo)

    monkeypatch.chdir(repo)
    return repo


def test_prune_central_dry_run(
    central_assets_repo: Path,
    assets_root: UPath,
) -> None:
    # Act
    result = runner.invoke(
        cli,
        [
            "prune",
            "--assets-root",
            str(assets_root),
            "--in-repo-path",
            "pointers",
        ],
    )

    # Assert
    assert result.exit_code == 0
    assert "uuid-orphan" in result.stdout
    assert "1 unreachable" in result.stdout
    assert "Dry run" in result.stdout
    assert (assets_root / "uuid-1").exists()
    assert (assets_root / "uuid-2").exists()
    assert (assets_root / "uuid-orphan").exists()


@pytest.mark.parametrize("assets_root", ["local", "s3"], indirect=True)
def test_prune_central_no_dry_run_deletes(
    central_assets_repo: Path,
    assets_root: UPath,
) -> None:
    # Act
    result = runner.invoke(
        cli,
        [
            "prune",
            "--assets-root",
            str(assets_root),
            "--in-repo-path",
            "pointers",
            "--no-dry-run",
        ],
    )

    # Assert
    assert result.exit_code == 0
    assert "Deleted 1" in result.stdout
    assert (assets_root / "uuid-1").exists()
    assert (assets_root / "uuid-2").exists()
    assert not (assets_root / "uuid-orphan").exists()


def test_prune_no_unreachable(
    central_assets_repo: Path,
    assets_root: UPath,
) -> None:
    # Arrange
    delete_freeze_path(assets_root / "uuid-orphan")

    # Act
    result = runner.invoke(
        cli,
        [
            "prune",
            "--assets-root",
            str(assets_root),
            "--in-repo-path",
            "pointers",
        ],
    )

    # Assert
    assert result.exit_code == 0
    assert "No unreachable assets found" in result.stdout


def test_prune_test_local_no_dry_run(
    local_assets_repo: Path,
    assets_root: UPath,
) -> None:
    # Act
    result = runner.invoke(
        cli,
        [
            "prune",
            "--assets-root",
            str(assets_root),
            "--scan-root",
            "tests",
            "--subdir",
            "freeze_assets",
            "--no-dry-run",
        ],
    )

    # Assert
    assert result.exit_code == 0
    assert "Deleted 1" in result.stdout
    assert (assets_root / "uuid-1").exists()
    assert (assets_root / "uuid-2").exists()
    assert not (assets_root / "uuid-orphan").exists()


def test_prune_fails_when_deleting_all_assets(
    central_assets_repo: Path,
    assets_root: UPath,
) -> None:
    # Act
    result = runner.invoke(
        cli,
        [
            "prune",
            "--assets-root",
            str(assets_root),
            "--in-repo-path",
            "wrong_directory",
            "--no-dry-run",
        ],
    )

    # Assert
    assert result.exit_code != 0
    assert "All 3 assets" in result.stderr
    assert "no assets will be deleted" in result.stderr
    assert (assets_root / "uuid-1").exists()
    assert (assets_root / "uuid-2").exists()
    assert (assets_root / "uuid-orphan").exists()


def test_prune_requires_exactly_one_storage() -> None:
    # Act / Assert
    neither = runner.invoke(cli, ["prune", "--assets-root", "assets_root"])
    assert neither.exit_code != 0
    assert "Exactly one of" in neither.stderr

    both = runner.invoke(
        cli,
        [
            "prune",
            "--assets-root",
            "assets_root",
            "--in-repo-path",
            "pointers",
            "--scan-root",
            "tests",
        ],
    )
    assert both.exit_code != 0
    assert "Exactly one of" in both.stderr


def test_prune_rejects_nested_subdir() -> None:
    # Act / Assert: a nested --subdir fails loudly rather than silently pruning nothing.
    result = runner.invoke(
        cli,
        [
            "prune",
            "--assets-root",
            "assets_root",
            "--scan-root",
            "tests",
            "--subdir",
            "_expectation/local",
        ],
    )
    assert result.exit_code != 0
    assert "single directory name" in result.stderr
