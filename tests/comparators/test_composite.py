# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

import dataclasses
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import polars as pl
import pytest
from upath import UPath

from pytest_freeze import register_comparator
from pytest_freeze._comparator_registry import ComparatorRegistry
from pytest_freeze.comparators._composite import CompositeComparator


class ComparableDataclassMixin:
    pass


class DataclassComparator(CompositeComparator[ComparableDataclassMixin]):
    def component_iterator(
        self, value: ComparableDataclassMixin
    ) -> Iterator[tuple[Any, UPath]]:
        for name, entry in {
            f.name: getattr(value, f.name)
            for f in dataclasses.fields(value)  # type: ignore
        }.items():
            if isinstance(entry, pl.DataFrame):
                yield entry, UPath(f"{name}.parquet")
            else:
                yield entry, UPath(name)


@dataclasses.dataclass
class ComparableDataclassTwo(ComparableDataclassMixin):
    c: pl.DataFrame
    d: pl.DataFrame


@dataclasses.dataclass
class ComparableDataclassOne(ComparableDataclassMixin):
    a: ComparableDataclassTwo
    b: pl.DataFrame


def test_load_asset_not_implemented(tmp_upath: UPath) -> None:
    with pytest.raises(NotImplementedError, match="DataclassComparator._load_asset"):
        DataclassComparator._load_asset(tmp_upath)


def test_update_asset_if_needed_update_composite(tmp_upath: UPath) -> None:
    # Arrange
    comparator = DataclassComparator()
    value = ComparableDataclassOne(
        a=ComparableDataclassTwo(
            c=pl.DataFrame({"c": [1, 2, 3]}),
            d=pl.DataFrame({"d": [4, 5, 6]}),
        ),
        b=pl.DataFrame({"b": [7, 8, 9]}),
    )

    # Wrap in context manager to avoid side effects on other tests
    with temporary_comparator_registry():
        # Arrange 2
        register_comparator(ComparableDataclassMixin, DataclassComparator)
        comparator.freeze_asset(value, tmp_upath / "asset")

        # Act
        value.a.c = pl.DataFrame({"c": [1000, 2000, 3000]})
        changed, remaining_paths = comparator.update_asset_if_needed(
            value,
            src_path=tmp_upath / "asset",
            dst_path=tmp_upath / "asset_new",
        )

    # Assert
    assert changed
    assert (tmp_upath / "asset_new" / "a" / "c.parquet").exists()
    assert not (tmp_upath / "asset_new" / "a" / "d.parquet").exists()
    assert not (tmp_upath / "asset_new" / "b.parquet").exists()
    assert len(remaining_paths) == 2
    assert UPath("a/d.parquet") in remaining_paths
    assert UPath("b.parquet") in remaining_paths


def test_update_asset_if_needed_update_other(tmp_upath: UPath) -> None:
    # Arrange
    register_comparator(ComparableDataclassMixin, DataclassComparator)
    comparator = DataclassComparator()
    value = ComparableDataclassOne(
        a=ComparableDataclassTwo(
            c=pl.DataFrame({"c": [1, 2, 3]}),
            d=pl.DataFrame({"d": [4, 5, 6]}),
        ),
        b=pl.DataFrame({"b": [7, 8, 9]}),
    )
    comparator.freeze_asset(value, tmp_upath / "asset")

    # Act
    value.b = pl.DataFrame({"b": [7000, 8000, 9000]})
    changed, remaining_paths = comparator.update_asset_if_needed(
        value,
        src_path=tmp_upath / "asset",
        dst_path=tmp_upath / "asset_new",
    )

    # Assert
    assert changed
    assert not (tmp_upath / "asset_new" / "a" / "c.parquet").exists()
    assert not (tmp_upath / "asset_new" / "a" / "d.parquet").exists()
    assert (tmp_upath / "asset_new" / "b.parquet").exists()
    assert len(remaining_paths) == 1
    assert UPath("a") in remaining_paths


@pytest.mark.parametrize("should_be_equal", [True, False])
def test_assert_asset_equal(tmp_upath: UPath, should_be_equal: bool) -> None:
    # Arrange
    comparator = DataclassComparator()
    value = ComparableDataclassOne(
        a=ComparableDataclassTwo(
            c=pl.DataFrame({"c": [1, 2, 3]}),
            d=pl.DataFrame({"d": [4, 5, 6]}),
        ),
        b=pl.DataFrame({"b": [7, 8, 9]}),
    )

    # Wrap in context manager to avoid side effects on other tests
    with temporary_comparator_registry():
        # Arrange 2
        register_comparator(ComparableDataclassMixin, DataclassComparator)
        comparator.freeze_asset(value, tmp_upath / "asset")

        if not should_be_equal:
            value.a.c = pl.DataFrame({"c": [1000, 2000, 3000]})

        # Act & assert
        if should_be_equal:
            comparator.assert_asset_equal(value, tmp_upath / "asset")
        else:
            with pytest.raises(AssertionError):
                comparator.assert_asset_equal(value, tmp_upath / "asset")


def test_update_copies_unchanged_directory(
    pytester: pytest.Pytester, tmp_path: Path
) -> None:
    """Test that unchanged nested composite directories are correctly copied during
    updates.

    When a CompositeComparator has a nested composite child (directory) that remains
    unchanged while another child is modified, the unchanged directory must be copied to
    the new target path.
    """
    # Arrange: Create conftest with nested dataclass comparator
    pytester.makeconftest(f"""
import dataclasses
from collections.abc import Iterator
from pathlib import Path
from typing import Any
import polars as pl
from upath import UPath
from pytest_freeze import CentralAssetStorage, InRepoFreezeContext, register_context, register_comparator
from pytest_freeze.comparators._composite import CompositeComparator

class Mixin: pass

class DC(CompositeComparator[Mixin]):
    def component_iterator(self, value: Mixin) -> Iterator[tuple[Any, UPath]]:
        for f in dataclasses.fields(value):
            v = getattr(value, f.name)
            yield v, UPath(f"{{f.name}}.parquet" if isinstance(v, pl.DataFrame) else f.name)

@dataclasses.dataclass
class Inner(Mixin):
    a: pl.DataFrame
    b: pl.DataFrame

@dataclasses.dataclass
class Outer(Mixin):
    inner: Inner
    other: pl.DataFrame

def pytest_freeze_configure() -> None:
    register_context("in-repo", InRepoFreezeContext, storage=CentralAssetStorage(path=Path({str(tmp_path)!r})))
    register_comparator(Mixin, DC)
    """)

    def make_test(other_val: list[int]) -> str:
        return f"""
import polars as pl
from pytest_freeze import FreezeAssertion
from conftest import Outer, Inner

def test_x(assert_freeze: FreezeAssertion) -> None:
    assert_freeze(Outer(
        inner=Inner(a=pl.DataFrame({{"a": [1]}}), b=pl.DataFrame({{"b": [2]}})),
        other=pl.DataFrame({{"other": {other_val}}}),
    ), asset_key="k")
"""

    # Act: Create initial assets, then update only 'other' (keeping 'inner' dir unchanged)
    pytester.makepyfile(make_test([1]))
    pytester.runpytest("--freeze-update").assert_outcomes(passed=1)

    pytester.makepyfile(make_test([999]))
    pytester.runpytest("--freeze-update").assert_outcomes(passed=1)

    # Assert: Verify nested directory was copied and other was updated
    base = tmp_path / "test_update_copies_unchanged_directory.py--test_x--k"
    assert (base / "k" / "inner" / "a.parquet").is_file()
    assert (base / "k" / "inner" / "b.parquet").is_file()
    assert pl.read_parquet(str(base / "k" / "other.parquet"))["other"].to_list() == [
        999
    ]


# ------------------------------------------- Helpers ------------------------------------------- #


@contextmanager
def temporary_comparator_registry() -> Iterator[None]:
    ComparatorRegistry.instance()
    assert ComparatorRegistry._instance is not None
    original_comparators = ComparatorRegistry._instance._comparators.copy()
    yield
    ComparatorRegistry._instance._comparators = original_comparators
