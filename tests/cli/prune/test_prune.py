# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from pathlib import Path

import pytest
from upath import UPath

from pytest_freeze._context._pointer_base import PointerBasedFreezeContext
from pytest_freeze._context.asset_storage import CentralAssetStorage
from pytest_freeze._context.local import LocalFreezeContext
from pytest_freeze._context.s3 import S3FreezeContext
from pytest_freeze._testing import (
    commit_and_push,
    init_repo_with_origin,
    write_pointer,
)
from pytest_freeze.cli.prune._git import git
from pytest_freeze.cli.prune._prune import (
    _is_pointer,
    collect_reachable_freeze_paths,
    delete_freeze_path,
    format_size_mib,
    freeze_path_size_mib,
    list_existing_freeze_paths,
)


def test_list_existing_freeze_paths(tmp_path: Path) -> None:
    # Arrange
    (tmp_path / "asset1").mkdir()
    (tmp_path / "asset2").mkdir()
    (tmp_path / "file.txt").write_text("not a dir")

    # Act
    assets = list_existing_freeze_paths(UPath(tmp_path))

    # Assert
    assert assets == {UPath(tmp_path / "asset1"), UPath(tmp_path / "asset2")}


def test_list_existing_freeze_paths_empty(tmp_path: Path) -> None:
    # Act
    assets = list_existing_freeze_paths(UPath(tmp_path))

    # Assert
    assert assets == set()


def test_list_existing_freeze_paths_nonexistent(tmp_path: Path) -> None:
    # Act / Assert
    with pytest.raises(FileNotFoundError, match="Assets root does not exist"):
        list_existing_freeze_paths(UPath(tmp_path / "nonexistent"))


@pytest.mark.parametrize("kind", ["local", "s3"])
def test_created_paths_are_listed(
    kind: str, tmp_path: Path, s3_tmp_path: UPath
) -> None:
    # Arrange
    # Set up a context that creates freeze paths in either local or S3 storage.
    storage = CentralAssetStorage(path=tmp_path / "pointer")
    context: PointerBasedFreezeContext
    if kind == "local":
        context = LocalFreezeContext(
            "local", storage=storage, local_path=tmp_path / "data"
        )
    else:
        context = S3FreezeContext("s3", storage=storage, s3_path=s3_tmp_path)

    # Create two freeze paths and record them
    created = set()
    for _ in range(2):
        freeze_path = context.create_freeze_path()
        (freeze_path / "value.txt").write_text("content")
        created.add(freeze_path.resolve())

    # Act
    listed = list_existing_freeze_paths(context.assets_root)

    # Assert
    assert listed == created


def test_collects_pointers_across_branches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Arrange
    repo = init_repo_with_origin(tmp_path)
    pointers = repo / "pointers"
    pointers.mkdir()
    write_pointer(pointers / "one.json", context="ctx", freeze_path="/assets/uuid-1")
    write_pointer(
        pointers / "one.json.new", context="ctx", freeze_path="/assets/uuid-2"
    )
    commit_and_push(repo, "Initial")

    git("checkout", "-b", "feature", cwd=repo)
    write_pointer(pointers / "two.json", context="ctx", freeze_path="/assets/uuid-3")
    write_pointer(repo / "irrelevant.json", context="ctx", freeze_path="/assets/uuid-4")
    commit_and_push(repo, "Add on feature", ref="feature")

    monkeypatch.chdir(repo)

    # Act
    reachable = collect_reachable_freeze_paths(
        in_repo_path=Path("pointers"), scan_root=None, subdir="_expectation"
    )

    # Assert
    assert reachable == {
        UPath("/assets/uuid-1").resolve(),
        UPath("/assets/uuid-2").resolve(),
        UPath("/assets/uuid-3").resolve(),
    }


def test_pointers_under_scan_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Arrange
    repo = init_repo_with_origin(tmp_path)

    expectation_dir = repo / "tests" / "asset_pointers"
    expectation_dir.mkdir(parents=True)
    write_pointer(
        expectation_dir / "one.json", context="ctx1", freeze_path="/assets/uuid-1"
    )
    write_pointer(
        repo / "irrelevant.json", context="ctx1", freeze_path="/assets/uuid-2"
    )
    (expectation_dir / "subdir").mkdir(parents=True)
    write_pointer(
        expectation_dir / "subdir" / "irrelevant.json",
        context="ctx1",
        freeze_path="/assets/uuid-3",
    )
    commit_and_push(repo, "Initial")

    monkeypatch.chdir(repo)

    # Act
    reachable = collect_reachable_freeze_paths(
        in_repo_path=None,
        scan_root=Path("tests"),
        subdir="asset_pointers",
    )

    # Assert
    assert reachable == {UPath("/assets/uuid-1").resolve()}


def test_malformed_pointer_warns(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # Arrange
    repo = init_repo_with_origin(tmp_path)

    pointers = repo / "pointers"
    pointers.mkdir(parents=True)
    (pointers / "malformed.json").write_text("invalid")
    commit_and_push(repo, "Initial")

    monkeypatch.chdir(repo)

    # Act
    reachable = collect_reachable_freeze_paths(
        in_repo_path=Path("pointers"),
        scan_root=None,
        subdir="_expectation",
    )

    # Assert
    assert reachable == set()
    captured = capsys.readouterr()
    assert "Warning: skipping json file" in captured.err


def test_is_pointer_no_subdir_marker() -> None:
    # Act / Assert
    assert _is_pointer("pointers/test_one.json", None)
    assert _is_pointer("pointers/nested/test_two.json.new", None)
    assert not _is_pointer("pointers/notes.md", None)


def test_is_pointer_with_subdir_marker() -> None:
    # Act / Assert
    assert _is_pointer("tests/unit/_expectation/test_foo.json", "_expectation")
    assert _is_pointer("tests/unit/_expectation/test_foo.json.new", "_expectation")
    assert not _is_pointer(
        "tests/unit/_expectation/nested/test_foo.json", "_expectation"
    )
    assert not _is_pointer("tests/unit/other/test_foo.json", "_expectation")


@pytest.mark.parametrize("kind", ["local", "s3"])
def test_delete_asset_deletes_directory(
    kind: str, tmp_path: Path, s3_tmp_path: UPath
) -> None:
    # Arrange
    asset_dir = (UPath(tmp_path) if kind == "local" else s3_tmp_path) / "asset"
    asset_dir.mkdir(parents=True)
    (asset_dir / "file.txt").write_text("content")

    # Act
    delete_freeze_path(asset_dir)

    # Assert
    assert not asset_dir.exists()


@pytest.mark.parametrize("kind", ["local", "s3"])
def test_size_of_freeze_path(kind: str, tmp_path: Path, s3_tmp_path: UPath) -> None:
    # Arrange
    asset_dir = (UPath(tmp_path) if kind == "local" else s3_tmp_path) / "asset"
    asset_dir.mkdir(parents=True)
    (asset_dir / "a.bin").write_bytes(b"x" * (2 * 1024**2))  # 2 MiB
    (asset_dir / "nested").mkdir()
    (asset_dir / "nested" / "b.bin").write_bytes(b"y" * (1024**2))  # 1 MiB

    # Act
    size = freeze_path_size_mib(asset_dir)

    # Assert
    assert size == pytest.approx(3.0)  # 3 MiB total


@pytest.mark.parametrize(
    ("size_mib", "expected"),
    [
        (0.0, "0.00 MiB"),
        (3.519, "3.52 MiB"),
        (1023.99, "1023.99 MiB"),
        (1024.0, "1.00 GiB"),
        (2048.0, "2.00 GiB"),
        (1536.0, "1.50 GiB"),
    ],
)
def test_format_size_mib(size_mib: float, expected: str) -> None:
    assert format_size_mib(size_mib) == expected
