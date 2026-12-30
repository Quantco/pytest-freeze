# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

import json
from collections.abc import Iterator
from typing import Any, ClassVar

import dataframely as dy
import polars as pl
from diffly.testing import assert_collection_equal
from typing_extensions import TypeVar
from upath import UPath

from ._composite import CompositeComparator
from .polars import PolarsComparator

C = TypeVar("C", bound=dy.Collection, default=dy.Collection)


class CollectionComparator(CompositeComparator[C]):
    """Comparator for `dataframely` collections.

    Loading an asset via [`load_asset`][pytest_freeze.Comparator.load_asset] requires
    the collection type to be passed as ``value_class``, and raises a ``ValueError``
    otherwise.

    Attributes:
        percentage_decimals: Number of decimal places in percentage outputs.
            Defaults to 4; override this class variable in a subclass to customize.
        top_k: Number of most frequent column changes to show. Only set this above
            zero if the contained data is non-sensitive, as actual values are
            included in assertion output.
    """

    percentage_decimals: ClassVar[int] = 4
    # Only enable for non-sensitive data: column change examples expose actual values.
    top_k: ClassVar[int] = 0

    @classmethod
    def _load_asset(cls, path: UPath, *, value_class: type[C] | None = None) -> C:
        """Load a frozen collection asset from the given path.

        Args:
            path: The path to the asset file/directory.
            value_class: The collection type to load as. This is required for
                CollectionComparator because the collection type determines how
                the parquet files are deserialized.

        Returns:
            The loaded collection.

        Raises:
            ValueError: If value_class is not provided.
        """
        if value_class is None:
            raise ValueError(
                "CollectionComparator.load_asset requires value_class to be specified. "
                "Pass the collection type as value_class."
            )
        return value_class.scan_parquet(str(path))

    def freeze_asset(self, value: C, path: UPath) -> None:
        """Freezes the collection as a freeze asset."""
        # Overwrite the default `CompositeComparator.freeze_asset` implementation
        # to make sure that we write the primary key to parquet metadata
        polars_version = tuple(int(version) for version in pl.__version__.split("."))
        if polars_version >= (1, 33):
            # The mkdir kwarg was only added in polars 1.33.0
            kwargs: dict[str, Any] = {"mkdir": True}
        else:  # pragma: no cover
            path.mkdir(parents=True, exist_ok=True)
            kwargs = {}

        for name, lf in value.to_dict().items():
            schema = value.member_schemas()[name]
            lf.sink_parquet(
                str(path / f"{name}.parquet"),
                metadata={"primary_key": json.dumps(schema.primary_key())},
                **kwargs,
            )

    def assert_asset_equal(self, value: C, path: UPath) -> None:
        # Overwrite the default `CompositeComparator.assert_asset_equal` implementation
        # to reuse the `diffly` built-in collection comparison logic.
        __tracebackhide__ = True

        assert_collection_equal(
            self._load_asset(path, value_class=type(value)),
            value,
            percentage_decimals=self.percentage_decimals,
            top_k_column_changes=self.top_k,
        )

    def component_iterator(self, value: C) -> Iterator[tuple[Any, UPath]]:
        for name, df in value.to_dict().items():
            yield df, UPath(f"{name}.parquet")

    def update_asset_if_needed(
        self,
        value: C,
        *,
        src_path: UPath,
        dst_path: UPath,
    ) -> tuple[bool, list[UPath]]:
        # Override `CompositeComparator.update_asset_if_needed` so that updated
        # members are written via a schema-aware `PolarsComparator`, which
        # embeds `primary_key` metadata. Delegating to a default `PolarsComparator`
        # (as the base class does via the registry) would strip that metadata,
        # since the registry has no knowledge of the member's schema.
        __tracebackhide__ = True

        dst_path.mkdir(parents=True, exist_ok=True)
        any_update_needed = False
        unmodified_relative_component_paths: list[UPath] = []

        members = value.to_dict()
        member_schemas = value.member_schemas()
        for name, member_value in members.items():
            relative_path = UPath(f"{name}.parquet")
            comparator = PolarsComparator(schema=member_schemas[name])
            # Collection members are data frames that can't introduce additional
            # nesting, so we do not need to consider recursive unmodified paths.
            component_updated, _ = comparator.update_asset_if_needed(
                member_value,
                src_path=src_path / relative_path,
                dst_path=dst_path / relative_path,
            )
            if component_updated:
                any_update_needed = True
            else:
                unmodified_relative_component_paths.append(relative_path)

        if any_update_needed:
            return True, unmodified_relative_component_paths
        return False, []
