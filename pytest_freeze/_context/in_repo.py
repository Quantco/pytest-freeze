# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

import shutil
import tempfile
import warnings
from pathlib import Path
from typing import Any

from upath import UPath

from pytest_freeze._utils import join_asset_name

from ._base import NEW_ASSET_SUFFIX, FreezeContext


class InRepoFreezeContext(FreezeContext):
    """Freeze context which puts freeze assets into the current repository."""

    def _asset_path(self, test_id: str, asset_key: str | None = None) -> Path:
        """Resolve the path to an asset for a given test."""
        asset_dir = self._in_repo_dir(test_id)
        return asset_dir / self.asset_name(test_id, asset_key)

    def freeze_path(self, test_id: str, asset_key: str | None = None) -> UPath | None:
        path = self._asset_path(test_id, asset_key)
        if not path.exists():
            return None
        return UPath(path)

    def resolve_asset_path(
        self,
        test_id: str,
        asset_key: str | None,
        *,
        asset_name: str | None,
        prefer_new: bool,
    ) -> UPath:
        # In-repo candidate assets are stored as per-file `.new` siblings inside the same
        # asset directory.
        asset_path = join_asset_name(
            self.expected_freeze_path(test_id, asset_key), asset_name
        )
        if (
            prefer_new
            and (
                new_path := asset_path.with_name(f"{asset_path.name}{NEW_ASSET_SUFFIX}")
            ).exists()
        ):
            return new_path

        return asset_path

    def create_freeze_path(self) -> UPath:
        return UPath(tempfile.mkdtemp())

    @staticmethod
    def _warn_if_metadata(metadata: dict[str, Any] | None) -> None:
        # In-repo assets have no pointer file, so custom metadata is ignored.
        if metadata:
            warnings.warn(
                "Custom metadata is ignored for in-repo freeze assets, "
                "which do not use pointer files.",
                stacklevel=3,
            )

    def update_freeze_path(
        self,
        test_id: str,
        path: UPath,
        asset_key: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        self._warn_if_metadata(metadata)
        freeze_path = self._asset_path(test_id, asset_key)
        if freeze_path.exists():
            shutil.rmtree(freeze_path)

        source_path = Path(path.as_posix())
        shutil.copytree(source_path, freeze_path)
        self.delete_freeze_path(path)

    def write_new_freeze_path(
        self,
        test_id: str,
        path: UPath,
        asset_key: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        self._warn_if_metadata(metadata)
        freeze_path = self._asset_path(test_id, asset_key)
        freeze_path.mkdir(parents=True, exist_ok=True)

        source_path = Path(path.as_posix())

        # Copy each item in the source path with a .new suffix
        for item in source_path.iterdir():
            new_name = f"{item.name}{NEW_ASSET_SUFFIX}"
            target = freeze_path / new_name

            # Remove existing .new asset if present
            if target.exists():
                if target.is_dir():
                    shutil.rmtree(target)
                else:
                    target.unlink()

            if item.is_dir():
                shutil.copytree(item, target)
            else:
                shutil.copy2(item, target)

        self.delete_freeze_path(path)

    def _list_all_asset_dirs(self, test_id: str) -> list[tuple[str | None, Path]]:
        """Return (asset_key, path) for all asset directories, real or .new-only."""
        asset_dir = self._in_repo_dir(test_id)
        if not asset_dir.exists():
            return []
        mapped = self.storage.map_test_id(test_id)
        result: list[tuple[str | None, Path]] = []
        if (asset_dir / mapped).is_dir():
            # Default asset (no asset_key): directory named exactly `mapped`
            result.append((None, asset_dir / mapped))
        result.extend(
            # Keyed asset: directory named `mapped--<key>`, key extracted by stripping prefix
            (p.name.removeprefix(f"{mapped}--"), p)
            for p in asset_dir.glob(f"{mapped}--*")
            if p.is_dir()
        )
        return result

    def list_asset_keys(self, test_id: str) -> list[str | None]:
        return [
            key
            for key, path in self._list_all_asset_dirs(test_id)
            if _has_real_assets(path)
        ]

    def list_new_only_asset_keys(self, test_id: str) -> list[str | None]:
        return [
            key
            for key, path in self._list_all_asset_dirs(test_id)
            if not _has_real_assets(path)
        ]

    @staticmethod
    def scan_asset_directories(*, root: Path, subdir: str, test_id: str) -> set[Path]:
        candidates: set[Path] = set()
        for match in root.glob(f"**/{subdir}/{test_id}"):
            if match.is_dir():
                candidates.add(match.parent)
        for match in root.glob(f"**/{subdir}/{test_id}--*"):
            if match.is_dir():
                candidates.add(match.parent)
        return candidates

    def delete_asset(self, test_id: str, asset_key: str | None = None) -> None:
        asset_path = self._asset_path(test_id, asset_key)
        if asset_path.exists():
            shutil.rmtree(asset_path)


def _has_real_assets(path: Path) -> bool:
    """Check if a directory contains at least one non-.new entry."""
    return any(not item.name.endswith(NEW_ASSET_SUFFIX) for item in path.iterdir())
