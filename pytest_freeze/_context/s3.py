# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from upath import UPath

from ._pointer_base import PointerBasedFreezeContext
from .asset_storage import AssetStorage


class S3FreezeContext(PointerBasedFreezeContext):
    """Freeze context which puts freeze assets into an S3 bucket.

    In order to reference the out-of-repo directory, an in-repo directory needs to be
    configured to store "pointer files".
    """

    def __init__(
        self, name: str, *, storage: AssetStorage, s3_path: str | UPath
    ) -> None:
        """
        Args:
            name: The name of the context.
            storage: Configuration for where to store pointer files. Use
                ``CentralAssetStorage(path=...)`` to store in a single directory, or
                ``TestLocalAssetStorage(subdir=...)`` to store next to each test file.
            s3_path: The S3 directory, provided as `s3://<bucket_name>/<path>` where
                the actual freeze assets are stored.
        """
        super().__init__(name, storage=storage)
        self.s3_path = UPath(s3_path)

    @property
    def assets_root(self) -> UPath:
        """The S3 directory where the actual freeze assets are stored."""
        return self.s3_path
