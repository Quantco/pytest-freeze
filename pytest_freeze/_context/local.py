# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from pathlib import Path

from upath import UPath

from ._pointer_base import PointerBasedFreezeContext
from .asset_storage import AssetStorage


class LocalFreezeContext(PointerBasedFreezeContext):
    """Freeze context which puts freeze assets into a local (out-of-repo) directory.

    In order to reference the out-of-repo directory, an in-repo directory needs to be
    configured to store "pointer files".
    """

    def __init__(self, name: str, *, storage: AssetStorage, local_path: Path) -> None:
        """
        Args:
            name: The name of the context.
            storage: Configuration for where to store pointer files. Use
                ``CentralAssetStorage(path=...)`` to store in a single directory, or
                ``TestLocalAssetStorage(subdir=...)`` to store next to each test file.
            local_path: The directory where the actual freeze assets are stored.
        """
        super().__init__(name, storage=storage)
        self.local_path = local_path

    @property
    def assets_root(self) -> UPath:
        """The local directory where the actual freeze assets are stored."""
        return UPath(self.local_path)
