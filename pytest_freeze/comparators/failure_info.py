# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from dataclasses import dataclass
from typing import TYPE_CHECKING, ClassVar, Generic, TypeVar

import dataframely as dy
from diffly.testing import assert_frame_equal
from upath import UPath

from pytest_freeze._asset_ref import FreezeAssetRef

from ._base import Comparator

C = TypeVar("C", bound=dy.Collection)


class FailureInfoComparator(Comparator[dy.FailureInfo]):
    """Comparator for `dataframely` failure info objects.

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
    def _load_asset(
        cls, path: UPath, *, value_class: type[dy.FailureInfo] | None = None
    ) -> dy.FailureInfo:
        return dy.FailureInfo.scan_parquet(str(path))

    @classmethod
    def asset_name(cls, asset_key: str | None = None) -> str | None:
        return f"{asset_key}.parquet" if asset_key is not None else "failure.parquet"

    def freeze_asset(self, value: dy.FailureInfo, path: UPath) -> None:
        value.write_parquet(str(path))

    def assert_asset_equal(self, value: dy.FailureInfo, path: UPath) -> None:
        __tracebackhide__ = True

        frozen = self._load_asset(path)
        # Even though failures _might_ have a primary key, this is not guaranteed.
        # Hence, we simply compare without primary key here. In dataframely v3, there
        # is also no API to know which schema a failure came from given the `FailureInfo`
        # object.
        assert_frame_equal(
            frozen._lf,
            value._lf,
            percentage_decimals=self.percentage_decimals,
            top_k_column_changes=self.top_k,
        )


# ------------------------------------ COLLECTION ------------------------------------ #


@dataclass
class CollectionFailureInfo(Generic[C]):
    """A dataclass bundling a failure info dictionary from collection filtering.

    Attributes:
        collection_type: The collection type whose filter produced the failures.
        failures: The failure info of each collection member, keyed by member name.
    """

    collection_type: type[C]
    failures: dict[str, dy.FailureInfo]


class CollectionFailureInfoComparator(Comparator[CollectionFailureInfo]):
    """Comparator for failure info objects returned by a collection filter.

    Loading an asset via [`load_asset`][pytest_freeze.Comparator.load_asset] requires
    the collection type to be passed as ``value_class``.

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
    def _load_asset(  # type: ignore[override]
        cls,
        path: UPath,
        *,
        value_class: type[C],
    ) -> CollectionFailureInfo[C]:
        failures = {
            key: dy.FailureInfo.scan_parquet(str(path / f"{key}.parquet"))
            for key, info in value_class.members().items()
            if not info.is_optional or (path / f"{key}.parquet").exists()
        }
        return CollectionFailureInfo(collection_type=value_class, failures=failures)

    if TYPE_CHECKING:

        @classmethod
        def load_asset(  # type: ignore[override]
            cls,
            asset_ref: FreezeAssetRef,
            *,
            prefer_new: bool = True,
            value_class: type[C],
        ) -> CollectionFailureInfo[C]: ...

    def freeze_asset(self, value: CollectionFailureInfo[C], path: UPath) -> None:
        for key, failure in value.failures.items():
            failure.write_parquet(str(path / f"{key}.parquet"), mkdir=True)

    def assert_asset_equal(self, value: CollectionFailureInfo[C], path: UPath) -> None:
        __tracebackhide__ = True

        frozen = self._load_asset(path, value_class=value.collection_type)
        assert set(frozen.failures.keys()) == set(value.failures.keys())
        for key, failure in value.failures.items():
            assert_frame_equal(
                frozen.failures[key]._lf,
                failure._lf,
                percentage_decimals=self.percentage_decimals,
                top_k_column_changes=self.top_k,
            )
