# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from pathlib import Path

from upath import UPath

from pytest_freeze._context._base import AssetPointer
from pytest_freeze._git import git

ONE_KEY_TEST = """
from pytest_freeze import FreezeAssertion

def test_freeze(assert_freeze: FreezeAssertion) -> None:
    assert_freeze("value1", asset_key="key1")
"""

TWO_KEYS_TEST = """
from pytest_freeze import FreezeAssertion

def test_freeze(assert_freeze: FreezeAssertion) -> None:
    assert_freeze("value1", asset_key="key1")
    assert_freeze("value2", asset_key="key2")
"""


def in_repo_context_conftest(tmp_path: Path) -> str:
    return f"""
    from pathlib import Path
    from pytest_freeze import CentralAssetStorage, InRepoFreezeContext, register_context

    def pytest_freeze_configure() -> None:
        register_context(
            "in-repo",
            InRepoFreezeContext,
            storage=CentralAssetStorage(path=Path({str(tmp_path)!r}))
        )
    """


def in_repo_context_conftest_test_local(asset_subdir: str = "_expectation") -> str:
    return f"""
    from pytest_freeze import TestLocalAssetStorage, InRepoFreezeContext, register_context

    def pytest_freeze_configure() -> None:
        register_context(
            "in-repo",
            InRepoFreezeContext,
            storage=TestLocalAssetStorage(subdir="{asset_subdir}"),
        )
    """


def in_repo_context_conftest_test_local_stem(
    asset_subdir: str = "_expectation",
) -> str:
    return f"""
    from pytest_freeze import TestLocalAssetStorage, InRepoFreezeContext, register_context, stem_test_id

    def pytest_freeze_configure() -> None:
        register_context(
            "in-repo",
            InRepoFreezeContext,
            storage=TestLocalAssetStorage(subdir="{asset_subdir}", map_test_id_fn=stem_test_id),
        )
    """


def local_context_conftest(tmp_path: Path) -> str:
    return f"""
    from pathlib import Path
    from pytest_freeze import CentralAssetStorage, LocalFreezeContext, register_context

    def pytest_freeze_configure() -> None:
        register_context(
            "local",
            LocalFreezeContext,
            storage=CentralAssetStorage(path=Path({str(tmp_path / "pointer")!r})),
            local_path=Path({str(tmp_path / "data")!r})
        )
    """


def init_repo_with_origin(tmp_path: Path) -> Path:
    """Create a bare ``origin`` and a working clone of it; return the clone."""
    origin = tmp_path / "origin.git"
    repo = tmp_path / "repo"
    git("init", "--bare", "-b", "main", str(origin))
    git("clone", str(origin), str(repo))
    git("config", "user.email", "test@test.com", cwd=repo)
    git("config", "user.name", "Test", cwd=repo)
    return repo


def commit(repo: Path, message: str) -> None:
    git("add", ".", cwd=repo)
    git("commit", "-m", message, cwd=repo)


def commit_and_push(repo: Path, message: str, ref: str = "main") -> None:
    commit(repo, message)
    git("push", "origin", ref, cwd=repo)


def write_pointer(path: Path, *, context: str, freeze_path: str) -> None:
    AssetPointer.make_new(context_name=context, freeze_path=UPath(freeze_path)).write(
        path
    )
