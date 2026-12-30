# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Concatenate, ParamSpec, TypeVar

import pytest
from upath import UPath

from pytest_freeze._context.asset_storage import CentralAssetStorage
from pytest_freeze._context.in_repo import InRepoFreezeContext
from pytest_freeze.comparators.directory import DirectoryComparator

from ._comparator_registry import ComparatorRegistry
from ._context import FreezeContext
from .comparators._base import Comparator
from .comparators.integer import IntegerComparator
from .comparators.string import StringComparator

PLUGIN_NAME = "freeze_plugin"
_REGISTERED_CONTEXTS: dict[str, FreezeContext] = {}

# ------------------------------------ PUBLIC API ------------------------------------ #

P = ParamSpec("P")
T = TypeVar("T")


def register_context(
    name: str,
    context: Callable[Concatenate[str, P], FreezeContext],
    *args: P.args,
    **kwargs: P.kwargs,
) -> None:
    """Register a new context with the specified name.

    This method must only be called from within the
    [`pytest_freeze_configure`][pytest_freeze.hookspecs.pytest_freeze_configure] hook.
    It must be called at least once. The first call to this method also establishes
    the default context.

    Args:
        name: The unique name of the context. Tests select a context by this name.
        context: The context class, or any other callable that creates the context.
            It is called with ``name`` followed by ``args`` and ``kwargs``.
        *args: Positional arguments forwarded to ``context``.
        **kwargs: Keyword arguments forwarded to ``context``, e.g. ``storage``.

    Raises:
        ValueError: If a context with the same name is already registered.
    """
    if name in _REGISTERED_CONTEXTS:
        raise ValueError(f"Context '{name}' is already registered.")
    _REGISTERED_CONTEXTS[name] = context(name, *args, **kwargs)


def register_comparator(type_: type[T], comparator: type[Comparator]) -> None:
    """Register a comparator for a specific type.

    This method must only be called from within the
    [`pytest_freeze_configure`][pytest_freeze.hookspecs.pytest_freeze_configure] hook.
    If not provided, users must rely on the default comparators or pass a custom
    comparator to the `assert_freeze` fixture.

    If called multiple times with the same type the comparator of the last call will be
    used for comparing the type. Any call to this method for a type that has a default
    comparator overwrites the default comparator for that type.

    Args:
        type_: The type for which to register the comparator.
        comparator: The comparator to register. It must be possible to initialize the
            comparator with no arguments.
    """
    ComparatorRegistry.instance().register(type_, comparator)


# ----------------------------------- INTERNAL API ----------------------------------- #


def clear_contexts() -> None:
    _REGISTERED_CONTEXTS.clear()


def register_default_comparators() -> None:
    ComparatorRegistry.instance().clear()

    register_comparator(str, StringComparator)
    register_comparator(int, IntegerComparator)
    register_comparator(UPath, DirectoryComparator)
    register_comparator(Path, DirectoryComparator)

    from .comparators.nested import NestedTypeComparator

    register_comparator(dict, NestedTypeComparator)
    register_comparator(list, NestedTypeComparator)

    try:
        import polars as pl

        from .comparators.polars import PolarsComparator

        register_comparator(pl.DataFrame, PolarsComparator)
        register_comparator(pl.LazyFrame, PolarsComparator)
    except ImportError:  # pragma: no cover
        pass

    try:
        import dataframely as dy

        from .comparators.collection import CollectionComparator
        from .comparators.failure_info import (
            CollectionFailureInfo,
            CollectionFailureInfoComparator,
            FailureInfoComparator,
        )

        register_comparator(dy.Collection, CollectionComparator)
        register_comparator(dy.FailureInfo, FailureInfoComparator)
        register_comparator(CollectionFailureInfo, CollectionFailureInfoComparator)
    except ImportError:  # pragma: no cover
        pass

    try:
        from pydantic import BaseModel

        from .comparators.pydantic import PydanticComparator

        register_comparator(BaseModel, PydanticComparator)
    except ImportError:  # pragma: no cover
        pass


@dataclass(frozen=True)
class FreezePlugin:
    write_new: bool
    update: bool
    force: bool
    defer_failures: bool
    ignore_unused: bool
    delete_unused: bool
    contexts: tuple[tuple[str, FreezeContext], ...] = field(
        default_factory=lambda: tuple(_REGISTERED_CONTEXTS.items())
    )

    def all_contexts(self) -> set[str]:
        if len(self.contexts) == 0:
            return {"dummy"}
        return {ctx[0] for ctx in self.contexts}

    def default_context(self) -> FreezeContext:
        if len(self.contexts) > 0:
            return self.contexts[0][1]
        return InRepoFreezeContext(
            "dummy", storage=CentralAssetStorage(path=Path(os.devnull))
        )

    def active_context(self, context_name: str | None) -> FreezeContext:
        if context_name is None:
            # Return the first registered context as default
            return self.default_context()
        else:
            try:
                return next(ctx for name, ctx in self.contexts if name == context_name)
            except StopIteration:
                raise ValueError(f"Context '{context_name}' is not registered.")


def get_plugin(config: pytest.Config) -> FreezePlugin:
    return config.pluginmanager.get_plugin(PLUGIN_NAME)  # type: ignore


def parse_context_name(config: pytest.Config) -> str | None:
    return config.getoption("freeze_context")
