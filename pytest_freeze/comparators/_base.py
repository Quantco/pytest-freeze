# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Generic, TypeVar

from upath import UPath

from pytest_freeze._asset_ref import FreezeAssetRef

T = TypeVar("T")


class Comparator(ABC, Generic[T]):
    """Generic base class for a comparator of a type."""

    @classmethod
    @abstractmethod
    def _load_asset(cls, path: UPath, *, value_class: type[T] | None = None) -> T:
        """Load a frozen asset from the given path.

        Args:
            path: The path to the asset file/directory.
            value_class: The class to use for deserializing the asset. Some comparators
                require this to reconstruct the asset into the correct type.

        Returns:
            The loaded asset value.
        """

    @classmethod
    def load_asset(
        cls,
        asset_ref: FreezeAssetRef,
        *,
        prefer_new: bool = True,
        value_class: type[T] | None = None,
    ) -> T:
        """Load a frozen asset described by an asset reference.

        Args:
            asset_ref: A reference bundling the freeze context, the producing test's
                ID, and an optional asset key.
            prefer_new: If True (default), prefer .new version if it exists.
            value_class: The class to use for deserializing the asset. Some comparators
                require this to reconstruct the asset into the correct type.

        Returns:
            The loaded asset value.

        Raises:
            RuntimeError: If freeze assets are not available.
        """
        asset_path = asset_ref.freeze_context.resolve_asset_path(
            asset_ref.test_id,
            asset_ref.asset_key,
            asset_name=cls.asset_name(asset_ref.asset_key),
            prefer_new=prefer_new,
        )

        if not asset_path.exists():
            raise RuntimeError(f"Freeze asset not found at '{asset_path}'.")

        return cls._load_asset(asset_path, value_class=value_class)

    @classmethod
    def asset_name(cls, asset_key: str | None = None) -> str | None:
        """Get the asset's path component within the freeze directory.

        Args:
            asset_key: An optional key to identify the asset. The default
                implementation returns it unchanged, so without a key, the asset is the
                whole freeze directory.

        Returns:
            The asset's path component (relative to the freeze path), or ``None`` if the
            asset *is* the freeze path itself (i.e. a whole-directory asset).
        """
        return asset_key

    @abstractmethod
    def freeze_asset(self, value: T, path: UPath) -> None:
        """Freeze the provided value to be used in later comparisons.

        Args:
            value: The value to freeze.
            path: The path where the asset should be stored. This is either a file
                or directory, depending on the asset name returned from
                [`asset_name`][pytest_freeze.Comparator.asset_name].
        """

    @abstractmethod
    def assert_asset_equal(self, value: T, path: UPath) -> None:
        """Assert that the provided value matches the frozen asset.

        Args:
            value: The value to compare against the frozen asset.
            path: The path where the frozen asset is stored. This is either a file
                or directory, depending on the asset name returned from
                [`asset_name`][pytest_freeze.Comparator.asset_name].

        Raises:
            AssertionError: If the asset does not match the stored value.

        Note:
            For improved usability, it is recommended to add `__tracebackhide__ = True`
            to the method body.

            Assertion direction matters for pytest diff output:

            - Plain assertions: use ``assert value == stored`` so that added elements
              appear as ``+`` in the diff.
            - Custom assertion helpers: ensure the argument order produces diffs where
              added elements appear as additions.
        """

    def update_asset_if_needed(
        self,
        value: T,
        *,
        src_path: UPath,
        dst_path: UPath,
    ) -> tuple[bool, list[UPath]]:
        """Update the freeze asset if the value does not match the existing asset.

        Args:
            value: The value to compare against the frozen asset.
            src_path: The path to the existing frozen asset.
            dst_path: The path where the asset should be updated. This is either a file
                or directory, depending on the asset name returned from
                [`asset_name`][pytest_freeze.Comparator.asset_name].

        Returns:
            A tuple (update_executed, unmodified_relative_paths) where the first entry
            shows if the asset was updated, and the second entry is a list of paths
            of components (relative to `src_path`) of the asset that were not modified
            during the update and thus need to be copied later on.
            There are three possible scenarios:

            1. `(True, [])`: If an update is executed and all components are
                modified, the list of unmodified paths is empty.
            2. `(True, [paths])`: If an update is executed and some components are
                not updated, the list contains the relative paths of those components.
            3. `(False, [])`: No update is executed. The list of unmodified paths is
                empty. (Note: If the compared asset is part of a larger structure, and
                a different part is updated, the caller will include the entire path
                of this asset in its list of unmodified paths.)

        Note:
            For improved usability, it is recommended to add `__tracebackhide__ = True`
            to the method body.
        """
        __tracebackhide__ = True

        try:
            self.assert_asset_equal(value, src_path)
            return False, []
        except Exception:
            # NOTE: We catch all exceptions here as we can also run into e.g. "file not
            #  found" errors.
            self.freeze_asset(value, dst_path)
            return True, []
