# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from __future__ import annotations

from typing import Any, TypeVar

from .comparators import Comparator

T = TypeVar("T")


class ComparatorRegistry:
    """Singleton registry for comparators."""

    # The singleton instance
    _instance: ComparatorRegistry | None = None

    def __init__(self) -> None:
        self._comparators: dict[type, type[Comparator]] = {}

    @classmethod
    def instance(cls) -> ComparatorRegistry:
        if cls._instance is None:
            cls._instance = ComparatorRegistry()
        return cls._instance

    def register(self, type_: type[T], comparator: type[Comparator]) -> None:
        self._comparators[type_] = comparator

    def clear(self) -> None:
        self._comparators.clear()

    def make_comparator(
        self, value: Any, comparator: Comparator | None = None, **kwargs: Any
    ) -> Comparator:
        if comparator is not None:
            return comparator

        dynamic_type: type | None = None
        dynamic_comparator: type[Comparator] | None = None
        for type_, registered_comparator in self._comparators.items():
            if not isinstance(value, type_):
                continue

            # Prefer the most specific match, i.e. the registered type that is a
            # subclass of the previous best match.
            if dynamic_type is None or issubclass(type_, dynamic_type):
                dynamic_type = type_
                dynamic_comparator = registered_comparator

        # If the comparator is still None, we could not find any registered one
        if dynamic_comparator is None:
            raise NotImplementedError(
                f"No comparator found for type '{type(value).__name__}'. "
                "Try explicitly passing a `comparator` to `assert_freeze` "
                "or register a custom comparator."
            )

        return dynamic_comparator(**kwargs)
