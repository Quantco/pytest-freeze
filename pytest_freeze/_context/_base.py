# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from __future__ import annotations

import json
import subprocess
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Self

from upath import UPath

from pytest_freeze._git import git

from .asset_storage import AssetStorage

NEW_ASSET_SUFFIX = ".new"


class FreezeContext(ABC):
    """Abstract base class for contexts that allow storing freeze assets.

    Tests do not need to call the methods of a context directly: `assert_freeze` and
    [`Comparator.load_asset`][pytest_freeze.Comparator.load_asset] use them. Methods
    that create, update, list or delete assets are documented for implementers of
    custom contexts.

    Attributes:
        name: The name the context is registered under.
        storage: Where assets or pointer files are stored within the repository.
    """

    def __init__(self, name: str, *, storage: AssetStorage) -> None:
        """
        Args:
            name: The name of the context.
            storage: Configuration for where to store assets or pointer files.
                Use ``CentralAssetStorage`` to store them in a single directory, or
                ``TestLocalAssetStorage`` to store them next to each test file.
        """
        self.name = name
        self.storage = storage

    def asset_name(self, test_id: str, asset_key: str | None) -> str:
        """Build the asset name from test_id and optional asset_key."""
        mapped = self.storage.map_test_id(test_id)
        return f"{mapped}--{asset_key}" if asset_key else mapped

    @abstractmethod
    def freeze_path(self, test_id: str, asset_key: str | None = None) -> UPath | None:
        """Get the path where committed freeze assets for the test case are stored.

        This always resolves the committed assets, never candidate (``.new``)
        replacements. Use
        [`resolve_asset_path`][pytest_freeze.FreezeContext.resolve_asset_path] to read
        an asset, which lets the context decide between committed and candidate assets.

        Args:
            test_id: The ID of the test case for which to get the freeze path.
            asset_key: An optional key to identify the specific asset within the test.

        Returns:
            The path to read freeze assets that were previously written. Regardless of
            the context, the path points to a directory. It is ``None`` if no freeze
            assets are currently stored.
        """

    def expected_freeze_path(self, test_id: str, asset_key: str | None = None) -> UPath:
        """Get the path where committed freeze assets for the test case are stored.

        This method is different to
        [`freeze_path`][pytest_freeze.FreezeContext.freeze_path] as it does not return
        an optional path but raises instead.

        Args:
            test_id: The ID of the test case for which to get the freeze path.
            asset_key: An optional key to identify the specific asset within the test.

        Returns:
            The path to read freeze assets that were previously written.

        Raises:
            RuntimeError: If freeze assets are not available.
        """
        path = self.freeze_path(test_id, asset_key)
        if path is None:
            raise RuntimeError(
                f"Freeze asset '{self.asset_name(test_id, asset_key)}' is not available."
            )
        return path

    @abstractmethod
    def resolve_asset_path(
        self,
        test_id: str,
        asset_key: str | None,
        *,
        asset_name: str | None,
        prefer_new: bool,
    ) -> UPath:
        """Resolve the file or directory to read for a single asset.

        Args:
            test_id: The ID of the test case that produced the asset.
            asset_key: An optional key identifying the specific asset within the test.
            asset_name: The asset's path component within the freeze path, or ``None`` if
                the asset *is* the freeze path itself (i.e. a whole-directory asset).
            prefer_new: If ``True``, prefer a candidate (``.new``) replacement asset when
                one exists.

        Returns:
            The path that should actually be read.
        """

    @abstractmethod
    def create_freeze_path(self) -> UPath:
        """Create a new path to store freeze assets.

        Returns:
            The path where freeze assets can be written to. This must be a directory.
        """

    @abstractmethod
    def update_freeze_path(
        self,
        test_id: str,
        path: UPath,
        asset_key: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Update the freeze path for the provided test case.

        Args:
            test_id: The ID of the test case for which to update the freeze path.
            path: The directory where the new freeze assets are stored. This method
                is allowed to delete this path if it will no longer be needed.
            asset_key: An optional key to identify the specific asset within the test.
            metadata: Optional custom metadata to store on the asset pointer. Contexts
                that do not use pointer files ignore this.
        """

    @abstractmethod
    def write_new_freeze_path(
        self,
        test_id: str,
        path: UPath,
        asset_key: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Write candidate (``.new``) freeze assets next to the existing assets.

        This method writes new candidate assets with a ``.new`` suffix, allowing users
        to review changes before accepting them.

        Args:
            test_id: The ID of the test case for which to write candidate assets.
            path: The directory where the new freeze assets are stored. This method
                is allowed to delete this path if it will no longer be needed.
            asset_key: An optional key to identify the specific asset within the test.
            metadata: Optional custom metadata to store on the asset pointer. Contexts
                that do not use pointer files ignore this.
        """

    @abstractmethod
    def list_new_only_asset_keys(self, test_id: str) -> list[str | None]:
        """List asset keys that only have ``.new`` candidate files (no real assets yet).

        Args:
            test_id: The ID of the test case for which to list assets.

        Returns:
            A list of asset keys. Contains ``None`` for the default asset (no
            asset_key).
        """

    @abstractmethod
    def list_asset_keys(self, test_id: str) -> list[str | None]:
        """List all asset keys that exist for the given test ID.

        Args:
            test_id: The ID of the test case for which to list assets.

        Returns:
            A list of asset keys. Contains ``None`` if the default asset (no asset_key)
            exists.
        """

    @staticmethod
    @abstractmethod
    def scan_asset_directories(*, root: Path, subdir: str, test_id: str) -> set[Path]:
        """Scan for all directories containing assets for the given test ID.

        This is used to find candidate directories when `TestLocalAssetStorage` is used and
        the asset directory cannot be inferred in other ways.

        Args:
            root: The root directory to scan.
            subdir: The subdirectory used by `TestLocalAssetStorage` (e.g. "_expectation").
            test_id: The ID of the test case for which to list assets.

        Returns:
            A set of directories containing assets for the given test ID.
        """

    @abstractmethod
    def delete_asset(self, test_id: str, asset_key: str | None = None) -> None:
        """Delete the asset for the given test ID and asset key.

        Args:
            test_id: The ID of the test case for which to delete the asset.
            asset_key: An optional key to identify the specific asset within the test.
        """

    def delete_freeze_path(self, path: UPath) -> None:
        """Delete a freeze path created by create_freeze_path().

        This is used to clean up unused temporary paths when an update is not needed.

        Args:
            path: The path to delete (must have been created by create_freeze_path()).
        """
        if path.exists():
            path.fs.rm(path.path, recursive=True)

    def _in_repo_dir(self, test_id: str) -> Path:
        """Get the in-repo directory that is used to store assets or pointers for the
        test with the given test ID.

        Args:
            test_id: The test ID to resolve the directory for.
        """
        return self.storage.asset_dir(test_id, type(self))


# ------------------------------------------------------------------------------------ #


@dataclass(frozen=True)
class AssetPointer:
    """Simple container for a "pointer" to remotely stored freeze assets."""

    context: str
    freeze_path: UPath
    metadata: dict[str, Any]

    @classmethod
    def make_new(
        cls,
        context_name: str,
        freeze_path: UPath,
        metadata: dict[str, Any] | None = None,
    ) -> Self:
        # Copy so we never mutate the caller-provided dict.
        metadata = dict(metadata) if metadata else {}
        # ``git`` is reserved and populated automatically; it wins on collision.
        if commit_sha := _get_git_commit_sha():
            metadata["git"] = {"commit_sha": commit_sha}
        return cls(context=context_name, freeze_path=freeze_path, metadata=metadata)

    # ---------------------------------- PERSISTENCE --------------------------------- #

    def write(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "context": self.context,
            "freeze_path": str(self.freeze_path),
            "metadata": self.metadata,
        }
        with path.open("w") as f:
            json.dump(data, f, indent=2)
            f.write("\n")  # Ensure trailing newline

    @classmethod
    def parse(cls, content: str) -> Self:
        data = json.loads(content)
        return cls(
            context=data["context"],
            freeze_path=UPath(data["freeze_path"]),
            metadata=data["metadata"],
        )

    @classmethod
    def read(cls, path: Path) -> Self:
        with path.open() as f:
            return cls.parse(f.read())


# --------------------------------------- UTILS -------------------------------------- #


def _get_git_commit_sha() -> str | None:
    try:
        return git("rev-parse", "HEAD").stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        # Not in a git repository or git is not installed
        return None
