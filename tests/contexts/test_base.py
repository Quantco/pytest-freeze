# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from pathlib import Path

import pytest
from upath import UPath

from pytest_freeze._context._base import AssetPointer


def test_asset_pointer(tmp_upath: UPath) -> None:
    pointer = AssetPointer.make_new("context", tmp_upath)
    assert "git" in pointer.metadata
    assert "commit_sha" in pointer.metadata["git"]


def test_asset_pointer_custom_metadata(tmp_upath: UPath) -> None:
    pointer = AssetPointer.make_new(
        "context", tmp_upath, metadata={"model_version": "v3", "dataset": "prod"}
    )
    assert pointer.metadata["model_version"] == "v3"
    assert pointer.metadata["dataset"] == "prod"
    # The reserved ``git`` key is still populated automatically.
    assert "commit_sha" in pointer.metadata["git"]


def test_asset_pointer_does_not_mutate_input(tmp_upath: UPath) -> None:
    metadata = {"model_version": "v3"}
    AssetPointer.make_new("context", tmp_upath, metadata=metadata)
    # The caller-provided dict must not gain the auto-populated ``git`` key.
    assert metadata == {"model_version": "v3"}


def test_asset_pointer_git_key_is_reserved(tmp_upath: UPath) -> None:
    # A user-provided ``git`` key is overwritten by the auto-collected commit info.
    pointer = AssetPointer.make_new(
        "context", tmp_upath, metadata={"git": "should-be-overwritten"}
    )
    assert isinstance(pointer.metadata["git"], dict)
    assert "commit_sha" in pointer.metadata["git"]


def test_asset_pointer_without_git(
    tmp_path: Path, tmp_upath: UPath, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Without a ``git`` executable, the pointer is created without commit info.
    monkeypatch.setenv("PATH", str(tmp_path))
    pointer = AssetPointer.make_new("context", tmp_upath, metadata={"source": "ci"})
    assert pointer.metadata == {"source": "ci"}
