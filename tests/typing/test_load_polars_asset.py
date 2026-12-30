# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from pathlib import Path
from unittest.mock import MagicMock

import dataframely as dy
import polars as pl
import pytest
from upath import UPath

from pytest_freeze import FreezeAssetRef, FreezeContext
from pytest_freeze.comparators.collection import CollectionComparator
from pytest_freeze.comparators.polars import PolarsComparator


class _TestCollection(dy.Collection):
    df: dy.LazyFrame[dy.Schema]


class _TestSchema(dy.Schema):
    col1 = dy.String()


@pytest.fixture()
def asset_ref(tmp_path: Path) -> FreezeAssetRef:
    """Provide a FreezeAssetRef backed by a temp directory with a test parquet."""
    asset_dir = tmp_path / "test1"
    asset_dir.mkdir()
    pl.DataFrame({"col1": ["a"]}).write_parquet(asset_dir / "df.parquet")

    ctx = MagicMock(spec=FreezeContext)
    ctx.expected_freeze_path.return_value = UPath(asset_dir)
    # Mirror the base-class default: join the asset name onto the committed freeze path.
    ctx.resolve_asset_path.side_effect = (
        lambda test_id, asset_key, *, asset_name, prefer_new: (
            UPath(asset_dir) / asset_name if asset_name else UPath(asset_dir)
        )
    )
    return FreezeAssetRef(freeze_context=ctx, test_id="test1")


def test_collection_subclass_return_type(asset_ref: FreezeAssetRef) -> None:
    """Providing a Collection subclass as value_class returns that subclass."""
    _: _TestCollection = CollectionComparator[_TestCollection].load_asset(
        asset_ref, value_class=_TestCollection
    )


def test_collection_rejects_invalid_value_class(asset_ref: FreezeAssetRef) -> None:
    with pytest.raises(Exception):
        CollectionComparator[str].load_asset(  # type: ignore[type-var]
            asset_ref,
            value_class=str,
        )


def test_polars_returns_lazyframe(asset_ref: FreezeAssetRef) -> None:
    _: pl.LazyFrame = PolarsComparator.load_asset(asset_ref)


def test_polars_returns_typed_lazyframe_with_schema(asset_ref: FreezeAssetRef) -> None:
    """Providing a Schema subclass as schema_class returns a typed LazyFrame."""
    _: dy.LazyFrame[_TestSchema] = PolarsComparator.load_asset(
        asset_ref, value_class=_TestSchema
    )
