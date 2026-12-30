# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from __future__ import annotations

import pytest
from upath import UPath

from pytest_freeze._comparator_registry import ComparatorRegistry
from pytest_freeze.comparators import Comparator


class _DummyComparator(Comparator[object]):
    @classmethod
    def _load_asset(
        cls, path: UPath, *, value_class: type[object] | None = None
    ) -> object:
        raise NotImplementedError

    def freeze_asset(self, value: object, path: UPath) -> None:
        raise NotImplementedError

    def assert_asset_equal(self, value: object, path: UPath) -> None:
        raise NotImplementedError


class BaseComparator(_DummyComparator): ...


class DerivedComparator(_DummyComparator): ...


class Base: ...


class Derived(Base): ...


# --------------------------------------- TESTS -------------------------------------- #


@pytest.fixture()
def registry() -> ComparatorRegistry:
    return ComparatorRegistry()


def test_most_specific_comparator_base_first(registry: ComparatorRegistry) -> None:
    # Register the base type before the derived type.
    registry.register(Base, BaseComparator)
    registry.register(Derived, DerivedComparator)

    assert isinstance(registry.make_comparator(Derived()), DerivedComparator)
    assert isinstance(registry.make_comparator(Base()), BaseComparator)


def test_most_specific_comparator_derived_first(registry: ComparatorRegistry) -> None:
    # Register the derived type before the base type to ensure ordering does not matter.
    registry.register(Derived, DerivedComparator)
    registry.register(Base, BaseComparator)

    assert isinstance(registry.make_comparator(Derived()), DerivedComparator)
    assert isinstance(registry.make_comparator(Base()), BaseComparator)
