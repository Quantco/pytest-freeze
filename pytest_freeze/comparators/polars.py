# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from __future__ import annotations

import json
from typing import TYPE_CHECKING, ClassVar, overload

import polars as pl
from diffly.testing import assert_frame_equal
from polars.testing import assert_frame_equal as pl_assert_frame_equal
from upath import UPath

from ._base import Comparator

if TYPE_CHECKING:  # pragma: no cover
    from typing import TypeVar

    import dataframely as dy

    from pytest_freeze._asset_ref import FreezeAssetRef

    S = TypeVar("S", bound=dy.Schema)


class PolarsComparator(Comparator[pl.DataFrame | pl.LazyFrame]):
    """Comparator for (optionally dataframely-typed) `polars` data and lazy frames.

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

    def __init__(
        self,
        *,
        schema: type[dy.Schema] | None = None,
        primary_key: str | list[str] | None = None,
        check_row_order: bool = False,
        check_dtypes: bool = True,
    ) -> None:
        """
        Args:
            schema: The schema of the data frame to compare. If provided, the schema's
                primary key is stored in the parquet metadata and used to match rows if
                row order is not checked.
            primary_key: The primary key of the data frame, either a single column
                name or a list of column names. It is a "lightweight"
                alternative to ``schema`` if the data frame does not have a schema. It
                has all the same practical implications. The primary key must not be
                provided if ``schema`` is provided.
            check_row_order: Whether to check that row order matches in the frozen
                asset.
            check_dtypes: Whether to check that the data type matches in the frozen
                asset.
        """
        if schema is not None and primary_key is not None:
            raise ValueError(
                "No more than one of `schema` or `primary_key` can be provided."
            )

        self.schema = schema
        self.primary_key = (
            [primary_key] if isinstance(primary_key, str) else primary_key
        )
        self.check_row_order = check_row_order
        self.check_dtypes = check_dtypes

    @overload  # type: ignore[override]
    @classmethod
    def _load_asset(
        cls,
        path: UPath,
        *,
        value_class: type[S],
    ) -> dy.LazyFrame[S]: ...

    @overload
    @classmethod
    def _load_asset(
        cls,
        path: UPath,
        *,
        value_class: None = ...,
    ) -> pl.LazyFrame: ...

    @classmethod
    def _load_asset(
        cls,
        path: UPath,
        *,
        value_class: type[pl.DataFrame | pl.LazyFrame] | type[dy.Schema] | None = None,
    ) -> pl.LazyFrame:
        result = pl.scan_parquet(str(path))
        if value_class is not None:
            import dataframely as dy

            if issubclass(value_class, dy.Schema):
                return value_class.cast(result)
        return result

    if TYPE_CHECKING:

        @overload  # type: ignore[override]
        @classmethod
        def load_asset(
            cls,
            asset_ref: FreezeAssetRef,
            *,
            prefer_new: bool = True,
            value_class: type[S],
        ) -> dy.LazyFrame[S]: ...

        @overload
        @classmethod
        def load_asset(
            cls,
            asset_ref: FreezeAssetRef,
            *,
            prefer_new: bool = True,
            value_class: None = ...,
        ) -> pl.LazyFrame: ...

        @classmethod
        def load_asset(
            cls,
            asset_ref: FreezeAssetRef,
            *,
            prefer_new: bool = True,
            value_class: type[dy.Schema] | None = None,
        ) -> pl.LazyFrame: ...

    @classmethod
    def asset_name(cls, asset_key: str | None = None) -> str | None:
        return f"{asset_key}.parquet" if asset_key is not None else "df.parquet"

    def freeze_asset(self, value: pl.DataFrame | pl.LazyFrame, path: UPath) -> None:
        if self.schema is not None:
            primary_key = self.schema.primary_key()
        else:
            primary_key = self.primary_key or []

        metadata = {"primary_key": json.dumps(primary_key)} if primary_key else {}
        if isinstance(value, pl.LazyFrame):
            value.sink_parquet(str(path), metadata=metadata)
        else:
            value.write_parquet(str(path), metadata=metadata)

    def assert_asset_equal(
        self, value: pl.DataFrame | pl.LazyFrame, path: UPath
    ) -> None:
        __tracebackhide__ = True

        frozen = self._load_asset(path)
        if self.check_row_order:
            pl_assert_frame_equal(
                frozen,
                value.lazy(),
                check_column_order=False,
                check_dtypes=self.check_dtypes,
            )
        else:
            primary_key = (
                self.schema.primary_key()
                if self.schema is not None and self.schema.primary_key()
                else self.primary_key
            )
            assert_frame_equal(
                frozen,
                value,
                primary_key=primary_key,
                check_dtypes=self.check_dtypes,
                percentage_decimals=self.percentage_decimals,
                top_k_column_changes=self.top_k,
            )
