# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from abc import ABC, abstractmethod
from collections.abc import Iterator
from typing import Any, Generic, TypeVar

from upath import UPath

from pytest_freeze._comparator_registry import ComparatorRegistry

from ._base import Comparator

T = TypeVar("T")


class CompositeComparator(Comparator[T], ABC, Generic[T]):
    """An ABC for comparators that allow to run assertions on subcomponents of the value
    that is compared, and update only the subcomponents that changed.

    This class contains implementations for : meth:`assert_asset_equal`,
    `freeze_asset` and `update_asset_if_needed` that iterate over the
    components of the value that should be compared, delegating to the appropriate
    comparator for each component. To use this class with these default methods,
    simply implement the `component_iterator` method.
    """

    # -------------------------------------- Custom Method -------------------------------------- #

    @abstractmethod
    def component_iterator(self, value: T) -> Iterator[tuple[Any, UPath]]:
        """An iterator that yields the components of the value that should be compared.

        Args:
            value: The value to compare against the frozen asset.

        Yields:
            Tuples `(component_value, relative_component_path)` where
            `component_value` is the value to compare and
            `relative_component_path` is the path (relative to the freeze
            path of the entire value) where the component is stored.
        """

    # ------------------------------------- Implementation -------------------------------------- #

    @classmethod
    def _load_asset(cls, path: UPath, *, value_class: type[T] | None = None) -> T:
        """Load a frozen asset from the given path.

        Note:
            This method is not implemented by default for CompositeComparator because
            reconstructing a composite value requires knowledge of the specific type
            structure. Subclasses that need to support `load_asset` must
            override this method.
        """
        raise NotImplementedError(
            f"{cls.__name__}._load_asset is not implemented. "
            "CompositeComparator subclasses must override this method to use "
            "load_asset."
        )

    def assert_asset_equal(self, value: T, path: UPath) -> None:
        __tracebackhide__ = True

        for (
            component_value,
            relative_component_path,
        ) in self.component_iterator(value):
            comparator = ComparatorRegistry.instance().make_comparator(
                component_value, None
            )
            comparator.assert_asset_equal(
                component_value, path / relative_component_path
            )

    def freeze_asset(self, value: T, path: UPath) -> None:
        path.mkdir(parents=True, exist_ok=True)
        for component_value, relative_component_path in self.component_iterator(value):
            comparator = ComparatorRegistry.instance().make_comparator(component_value)
            comparator.freeze_asset(component_value, path / relative_component_path)

    def update_asset_if_needed(
        self,
        value: T,
        *,
        src_path: UPath,
        dst_path: UPath,
    ) -> tuple[bool, list[UPath]]:
        __tracebackhide__ = True

        dst_path.mkdir(parents=True, exist_ok=True)
        any_update_needed = False
        unmodified_relative_component_paths: list[UPath] = []

        # Iterate over each component of the value that should be compared.
        for component_value, relative_component_path in self.component_iterator(value):
            # Perform the recursive update on the component, gathering paths that
            # were not modified.
            comparator = ComparatorRegistry.instance().make_comparator(
                component_value, None
            )
            component_updated, recursive_unmodified_relative_paths = (
                comparator.update_asset_if_needed(
                    component_value,
                    src_path=src_path / relative_component_path,
                    dst_path=dst_path / relative_component_path,
                )
            )

            # For the components of the recursive call that were not modified, add the
            # paths to the unmodified paths, adjusting them to be relative to the
            # current component.
            unmodified_relative_component_paths.extend(
                relative_component_path / path
                for path in recursive_unmodified_relative_paths
            )

            if component_updated:
                any_update_needed = True
            else:
                # If the component did not need an update, add its path unmodified paths.
                unmodified_relative_component_paths.append(relative_component_path)

        if any_update_needed:
            return True, unmodified_relative_component_paths

        return False, []
