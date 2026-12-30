# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from upath import UPath

from pytest_freeze._context._base import NEW_ASSET_SUFFIX, AssetPointer, FreezeContext
from pytest_freeze._utils import join_asset_name

JSON_SUFFIX = ".json"
JSON_NEW_SUFFIX = JSON_SUFFIX + NEW_ASSET_SUFFIX  # ".json.new"


class PointerBasedFreezeContext(FreezeContext, ABC):
    """Abstract base class for contexts that store freeze assets outside of the
    repository and use pointer files in the repository to reference them."""

    @property
    @abstractmethod
    def assets_root(self) -> UPath:
        """Root location where the actual (out-of-repo) freeze assets are stored."""

    def create_freeze_path(self) -> UPath:
        freeze_path = self.assets_root / str(uuid.uuid4())
        # Local backends need the directory to exist before leaf assets are written
        # into it. On S3 there are no real directories, and mkdir is a no-op.
        freeze_path.mkdir(parents=True)
        return freeze_path

    def _pointer_path(self, test_id: str, asset_key: str | None = None) -> Path:
        """Resolve the path to a pointer file for a given test."""
        pointer_dir = self._in_repo_dir(test_id)
        return pointer_dir / f"{self.asset_name(test_id, asset_key)}{JSON_SUFFIX}"

    def _read_pointer(self, pointer_path: Path) -> UPath:
        """Read the freeze path from a pointer file."""
        return self._resolve_pointer(AssetPointer.read(pointer_path), pointer_path)

    def _resolve_pointer(self, pointer: AssetPointer, source: Path | str) -> UPath:
        """Resolve the freeze path of a pointer against the assets root.

        Pointer files only store the path, so the storage options of the assets root
        (e.g. the S3 endpoint) are applied to it.

        Args:
            pointer: The parsed pointer.
            source: Where the pointer was read from, used in error messages.
        """
        freeze_path = pointer.freeze_path
        if freeze_path.protocol != self.assets_root.protocol:
            raise ValueError(
                f"Pointer file '{source}' references '{freeze_path}', which is "
                f"not on the file system of the assets root '{self.assets_root}'."
            )
        return UPath(
            str(freeze_path),
            protocol=self.assets_root.protocol,
            **self.assets_root.storage_options,
        )

    def freeze_path(self, test_id: str, asset_key: str | None = None) -> UPath | None:
        pointer_path = self._pointer_path(test_id, asset_key)
        if not pointer_path.exists():
            return None
        return self._read_pointer(pointer_path)

    def resolve_asset_path(
        self,
        test_id: str,
        asset_key: str | None,
        *,
        asset_name: str | None,
        prefer_new: bool,
    ) -> UPath:
        # If new assets should be preferred, and a new pointer file exists, use that.
        # Otherwise, fall back to the expected freeze path.
        if (
            prefer_new
            and (
                new_pointer_path := self._pointer_path(test_id, asset_key).with_suffix(
                    JSON_NEW_SUFFIX
                )
            ).exists()
        ):
            freeze_path = self._read_pointer(new_pointer_path)
        else:
            freeze_path = self.expected_freeze_path(test_id, asset_key)

        return join_asset_name(freeze_path, asset_name)

    def update_freeze_path(
        self,
        test_id: str,
        path: UPath,
        asset_key: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        pointer = AssetPointer.make_new(
            context_name=self.name, freeze_path=path, metadata=metadata
        )
        target = self._pointer_path(test_id, asset_key)

        if target.exists():
            target.unlink()
        pointer.write(target)

    def write_new_freeze_path(
        self,
        test_id: str,
        path: UPath,
        asset_key: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        pointer = AssetPointer.make_new(
            context_name=self.name, freeze_path=path, metadata=metadata
        )
        target = self._pointer_path(test_id, asset_key).with_suffix(JSON_NEW_SUFFIX)

        if target.exists():
            target.unlink()
        pointer.write(target)

    def _list_all_pointer_entries(
        self, test_id: str
    ) -> list[tuple[str | None, Path, Path]]:
        """Return (asset_key, json_path, json_new_path) for all keys with any pointer
        file."""
        pointer_dir = self._in_repo_dir(test_id)
        if not pointer_dir.exists():
            return []
        mapped = self.storage.map_test_id(test_id)
        result: list[tuple[str | None, Path, Path]] = []

        # Default asset (no asset_key): pointer files named `mapped.json` / `mapped.json.new`
        json_path = pointer_dir / f"{mapped}{JSON_SUFFIX}"
        new_path = pointer_dir / f"{mapped}{JSON_NEW_SUFFIX}"
        if json_path.is_file() or new_path.is_file():
            result.append((None, json_path, new_path))

        # Keyed assets: collect unique existing json_paths from both `.json` and `.json.new` pointer files
        keyed_json_paths = {
            p for p in pointer_dir.glob(f"{mapped}--*{JSON_SUFFIX}") if p.is_file()
        } | {
            p.with_suffix("")
            for p in pointer_dir.glob(f"{mapped}--*{JSON_NEW_SUFFIX}")
            if p.is_file()
        }
        result.extend(
            (p.stem.removeprefix(f"{mapped}--"), p, p.with_suffix(JSON_NEW_SUFFIX))
            for p in keyed_json_paths
        )

        return result

    def list_asset_keys(self, test_id: str) -> list[str | None]:
        return [
            key
            for key, json_path, _ in self._list_all_pointer_entries(test_id)
            if json_path.is_file()
        ]

    def list_new_only_asset_keys(self, test_id: str) -> list[str | None]:
        return [
            key
            for key, json_path, new_path in self._list_all_pointer_entries(test_id)
            if not json_path.is_file() and new_path.is_file()
        ]

    @staticmethod
    def scan_asset_directories(*, root: Path, subdir: str, test_id: str) -> set[Path]:
        candidates: set[Path] = set()
        for match in root.glob(f"**/{subdir}/{test_id}{JSON_SUFFIX}"):
            if match.is_file():
                candidates.add(match.parent)
        for match in root.glob(f"**/{subdir}/{test_id}--*{JSON_SUFFIX}"):
            if match.is_file():
                candidates.add(match.parent)
        return candidates

    def delete_asset(self, test_id: str, asset_key: str | None = None) -> None:
        pointer_path = self._pointer_path(test_id, asset_key)
        if pointer_path.exists():
            pointer_path.unlink()
        new_path = pointer_path.with_suffix(JSON_NEW_SUFFIX)
        if new_path.exists():
            new_path.unlink()
