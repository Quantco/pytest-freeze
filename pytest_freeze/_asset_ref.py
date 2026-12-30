# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from __future__ import annotations

from dataclasses import dataclass

from upath import UPath

from pytest_freeze._context import FreezeContext


@dataclass(frozen=True)
class FreezeAssetRef:
    """A runtime handle to a freeze asset produced by another freeze test.

    Bundles the used `FreezeContext`, the producing test's ID, and an optional
    asset key.

    Attributes:
        freeze_context: The freeze context the asset is stored in.
        test_id: The ID of the test that produced the asset.
        asset_key: The asset key used by the producing test, or ``None`` if it did not
            specify one.
    """

    freeze_context: FreezeContext
    test_id: str
    asset_key: str | None = None

    def path(self) -> UPath:
        """The committed freeze path that the asset reference points to.

        This is the directory containing the asset, not the asset file itself. Use
        [`Comparator.load_asset`][pytest_freeze.Comparator.load_asset] to load the
        asset.

        Raises:
            RuntimeError: If the asset is not available.
        """
        return self.freeze_context.expected_freeze_path(self.test_id, self.asset_key)
