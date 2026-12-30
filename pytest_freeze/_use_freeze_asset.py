# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from __future__ import annotations

import functools
import inspect
from collections.abc import Callable
from typing import TypeVar

from pytest_freeze._asset_ref import FreezeAssetRef
from pytest_freeze._context import FreezeContext

F = TypeVar("F", bound=Callable[..., object])

# Attribute name used to store fixture-level freeze dependencies on the fixture function.
FREEZE_USES_ATTR = "__pytest_freeze_uses__"

# Name of the parameter the user must declare on the wrapped fixture.
_ASSET_POINTER_PARAM = "asset_pointer"

# Name of the parameter the rewriter injects in its place so pytest resolves the
# `freeze_context` fixture.
_FREEZE_CONTEXT_PARAM = "freeze_context"


def use_freeze_asset(*, id: str, asset_key: str | None = None) -> Callable[[F], F]:
    """Decorate a fixture to enable it to load an asset produced by a freeze test and
    mark it as depending on that freeze test.

    The wrapped fixture must declare a parameter named `asset_pointer`. The decorator
    rewrites the fixture's signature to replace that parameter with `freeze_context`
    so that this fixture can be used. At call time, the decorator builds a
    `FreezeAssetRef` instance using the provided `id` and `asset_key` as well as
    the `freeze_context` fixture. The user's fixture body receives the constructed
    `FreezeAssetRef` as `asset_pointer` and can pass it to `Comparator.load_asset`.

    The decorator also ensures that `pytest_freeze` correctly resolves freeze test
    dependencies that are introduced when freeze tests use decorated fixtures.

    Other fixture parameters pass through unchanged.

    Args:
        id: The ID of the freeze test that produces the asset to load.
        asset_key: The optional asset key of the asset to load.

    Returns:
        A decorator that rewrites the fixture as described above.

    Raises:
        TypeError: When decorating, if the decorator is placed above
            ``@pytest.fixture``, if the fixture does not declare an ``asset_pointer``
            parameter, or if it already declares a ``freeze_context`` parameter.

    Note:
        Place this decorator below `@pytest.fixture` so the rewrite lands on the
        underlying function:
        ```
        @pytest.fixture
        @use_freeze_asset(id="test_a")
        def asset_a(asset_pointer: FreezeAssetRef) -> str:
            return StringComparator.load_asset(asset_pointer)
        ```
    """

    def decorate(func: F) -> F:
        if hasattr(func, "_pytestfixturefunction") or hasattr(
            func, "_fixture_function_marker"
        ):
            raise TypeError(
                "@use_freeze_asset must be applied below @pytest.fixture, not above "
                "it. Swap the decorator order so @pytest.fixture is on top."
            )

        sig = inspect.signature(func)
        params = list(sig.parameters.values())

        try:
            asset_pointer_index = next(
                i for i, p in enumerate(params) if p.name == _ASSET_POINTER_PARAM
            )
        except StopIteration:
            raise TypeError(
                f"@use_freeze_asset requires the wrapped fixture to declare a "
                f"parameter named {_ASSET_POINTER_PARAM!r}."
            ) from None

        if any(p.name == _FREEZE_CONTEXT_PARAM for p in params):
            raise TypeError(
                f"@use_freeze_asset cannot wrap a fixture that already declares a "
                f"{_FREEZE_CONTEXT_PARAM!r} parameter; remove it and use "
                f"{_ASSET_POINTER_PARAM!r} instead."
            )

        # Alter the signature: replace `asset_pointer` with `freeze_context` to ensure
        # that pytest injects the `freeze_context` fixture so that it can be passed into
        # the `FreezeAssetRef` instance that is constructed at execution time.
        # This only changes the signature that pytest sees. The actual fixture function
        # still has the `asset_pointer` parameter and receives the constructed
        # `FreezeAssetRef`.
        new_params = list(params)
        original_param = new_params[asset_pointer_index]
        new_params[asset_pointer_index] = inspect.Parameter(
            _FREEZE_CONTEXT_PARAM,
            kind=original_param.kind,
            default=original_param.default,
            annotation=FreezeContext,
        )
        new_sig = sig.replace(parameters=new_params)

        def _rebind_kwargs(
            args: tuple[object, ...], kwargs: dict[str, object]
        ) -> dict[str, object]:
            # Bind against the wrapper's (new) signature so positional args land on the
            # right parameter names, then translate to the original signature: drop
            # `freeze_context` and inject `asset_pointer` carrying the constructed ref.
            bound = new_sig.bind(*args, **kwargs)
            bound.apply_defaults()
            inner = dict(bound.arguments)
            freeze_context = inner.pop(_FREEZE_CONTEXT_PARAM)
            inner[_ASSET_POINTER_PARAM] = FreezeAssetRef(
                freeze_context=freeze_context,
                test_id=id,
                asset_key=asset_key,
            )
            return inner

        if inspect.isgeneratorfunction(func):

            @functools.wraps(func)
            def wrapper(*args: object, **kwargs: object) -> object:
                yield from func(**_rebind_kwargs(args, kwargs))
        else:

            @functools.wraps(func)
            def wrapper(*args: object, **kwargs: object) -> object:
                return func(**_rebind_kwargs(args, kwargs))

        # `functools.wraps` sets `__wrapped__`, which makes `inspect.signature()` return
        # the wrapped function's original signature. Override `__signature__` so pytest's
        # fixture resolution sees the rewritten parameter list.
        wrapper.__signature__ = new_sig  # type: ignore[attr-defined]

        # Mark the wrapped function as depending on the freeze test identified by `id`
        # so that pytest_freeze can correctly resolve dependencies.
        setattr(wrapper, FREEZE_USES_ATTR, (id,))

        return wrapper  # type: ignore[return-value]

    return decorate
